-- Engine results depend only on the game, so both players share one copy.
-- Summaries say which moves are "mine" and stay per user in game_analyses.
begin;

create table public.shared_game_analyses (
  nyt_game_id text not null,
  analysis_version text not null,
  turn_analyses jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (nyt_game_id, analysis_version)
);

alter table public.shared_game_analyses enable row level security;
revoke all on public.shared_game_analyses from public, anon, authenticated;
grant all on public.shared_game_analyses to service_role;

-- No writes between the copy below and the new save function.
lock table public.game_analyses in share row exclusive mode;

-- Where both players saved the same result, keep the older save's. The old
-- column stays as it was, so this migration can be undone without losing work.
insert into public.shared_game_analyses (nyt_game_id, analysis_version, turn_analyses)
  select a.nyt_game_id, a.analysis_version, jsonb_object_agg(entry.key, entry.value order by a.updated_at desc)
  from public.game_analyses a cross join lateral jsonb_each(a.turn_analyses) entry
  group by a.nyt_game_id, a.analysis_version;

comment on column public.game_analyses.turn_analyses is
  'Unused since shared_game_analyses. Kept as a copy of results saved before it.';

-- The foreign key on game_analyses rejects accounts that have not imported the
-- game before anything shared is written. A saved result is never replaced:
-- samples are seeded, so an honest second result is the same.
create or replace function public.save_crossplay_analysis(
  account_id uuid, game_id text, version text, snapshot jsonb
) returns void language plpgsql set search_path = public as $$
begin
  insert into game_analyses (user_id, nyt_game_id, analysis_version, win_trend, move_quality)
    values (account_id, game_id, version, snapshot->'win_trend', snapshot->'move_quality')
    on conflict (user_id, nyt_game_id, analysis_version) do update set
      win_trend = coalesce(excluded.win_trend, game_analyses.win_trend),
      move_quality = coalesce(excluded.move_quality, game_analyses.move_quality),
      updated_at = now();
  if coalesce(snapshot->'turn_analyses', '{}'::jsonb) <> '{}'::jsonb then
    insert into shared_game_analyses (nyt_game_id, analysis_version, turn_analyses)
      values (game_id, version, snapshot->'turn_analyses')
      on conflict (nyt_game_id, analysis_version) do update set
        turn_analyses = excluded.turn_analyses || shared_game_analyses.turn_analyses,
        updated_at = now();
  end if;
end;
$$;

-- One account's view: its own summaries and the game's shared results.
create function public.load_crossplay_analysis(account_id uuid, game_id text, version text)
returns jsonb language sql stable set search_path = public as $$
  select jsonb_build_object('version', version, 'win_trend', a.win_trend, 'move_quality', a.move_quality,
                            'turn_analyses', coalesce(s.turn_analyses, '{}'::jsonb))
  from crossplay_games g
  left join game_analyses a on a.user_id = g.user_id and a.nyt_game_id = g.nyt_game_id
    and a.analysis_version = version
  left join shared_game_analyses s on s.nyt_game_id = g.nyt_game_id and s.analysis_version = version
  where g.user_id = account_id and g.nyt_game_id = game_id
    and (a.user_id is not null or s.nyt_game_id is not null);
$$;

-- As before, except that a job starts from the shared results.
create or replace function public.claim_crosscheck_hosted_analysis(
  account_id uuid, game_id text, worker_profile integer, engine_version text, allow_start boolean
) returns jsonb language plpgsql set search_path = public as $$
declare
  job crosscheck_analysis_jobs%rowtype;
begin
  -- All changes for one game take the same lock as reset.
  perform 1 from crossplay_games
    where user_id = account_id and nyt_game_id = game_id and review->>'status' = 'completed'
    for update;
  if not found then return null; end if;

  select * into job from crosscheck_analysis_jobs where user_id = account_id and nyt_game_id = game_id;
  if found and (job.state <> 'running' or job.expires_at > now()) then
    return jsonb_build_object('state', job.state, 'profile', job.profile);
  end if;
  if not allow_start then return null; end if;

  insert into crosscheck_analysis_jobs (user_id, nyt_game_id, generation, profile, state, expires_at)
    values (account_id, game_id, gen_random_uuid(), worker_profile, 'running', now() + interval '90 seconds')
    on conflict (user_id, nyt_game_id) do update set
      generation = excluded.generation, profile = excluded.profile, state = excluded.state,
      sequence = 0, expires_at = excluded.expires_at
    returning * into job;
  return jsonb_build_object('state', job.state, 'dispatch', true, 'generation', job.generation,
                            'sequence', job.sequence,
                            'stored_analysis', load_crossplay_analysis(account_id, game_id, engine_version));
end;
$$;

-- Clears the shared results for both players, and this account's summaries and job.
create or replace function public.reset_crosscheck_hosted_analysis(account_id uuid, game_id text)
returns void language plpgsql set search_path = public as $$
begin
  perform 1 from crossplay_games where user_id = account_id and nyt_game_id = game_id for update;
  if not found then return; end if;
  delete from crosscheck_analysis_jobs where user_id = account_id and nyt_game_id = game_id;
  delete from game_analyses where user_id = account_id and nyt_game_id = game_id;
  delete from shared_game_analyses where nyt_game_id = game_id;
end;
$$;

-- Shared results go when the last account that has the game does. Deleting an
-- account cascades here under another role, so this runs as the owner.
create function public.delete_unowned_game_analyses()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  delete from shared_game_analyses s using removed r
    where s.nyt_game_id = r.nyt_game_id
      and not exists (select 1 from crossplay_games g where g.nyt_game_id = r.nyt_game_id);
  return null;
end;
$$;
create index crossplay_games_nyt_game_idx on public.crossplay_games (nyt_game_id);
create trigger crossplay_games_delete_shared_analyses
  after delete on public.crossplay_games referencing old table as removed
  for each statement execute function public.delete_unowned_game_analyses();

revoke all on function public.load_crossplay_analysis(uuid, text, text) from public, anon, authenticated;
grant execute on function public.load_crossplay_analysis(uuid, text, text) to service_role;
revoke all on function public.delete_unowned_game_analyses() from public, anon, authenticated;

commit;
