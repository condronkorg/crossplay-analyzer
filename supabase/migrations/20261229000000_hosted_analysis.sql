-- The hosted engine can update one imported game through a short-lived job.
create table public.crosscheck_analysis_jobs (
  user_id uuid not null,
  nyt_game_id text not null,
  generation uuid not null unique,
  profile integer not null check (profile between 1 and 3),
  state text not null check (state in ('running', 'complete', 'failed')),
  sequence integer not null default 0 check (sequence >= 0),
  expires_at timestamptz not null,
  primary key (user_id, nyt_game_id),
  foreign key (user_id, nyt_game_id)
    references public.crossplay_games (user_id, nyt_game_id) on delete cascade
);

alter table public.crosscheck_analysis_jobs enable row level security;
revoke all on public.crosscheck_analysis_jobs from public, anon, authenticated;
grant all on public.crosscheck_analysis_jobs to service_role;

create function public.claim_crosscheck_hosted_analysis(
  account_id uuid, game_id text, worker_profile integer, engine_version text, allow_start boolean
) returns jsonb language plpgsql set search_path = public as $$
declare
  job crosscheck_analysis_jobs%rowtype;
  saved jsonb;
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
  select jsonb_build_object('version', analysis_version, 'win_trend', win_trend,
                            'move_quality', move_quality, 'turn_analyses', turn_analyses)
    into saved from game_analyses
    where user_id = account_id and nyt_game_id = game_id and analysis_version = engine_version;
  return jsonb_build_object('state', job.state, 'dispatch', true, 'generation', job.generation,
                            'sequence', job.sequence, 'stored_analysis', saved);
end;
$$;

create function public.save_crosscheck_hosted_analysis(
  job_generation uuid, job_sequence integer, job_status text, version text, snapshot jsonb
) returns boolean language plpgsql set search_path = public as $$
declare
  job crosscheck_analysis_jobs%rowtype;
begin
  perform 1 from crossplay_games g join crosscheck_analysis_jobs j using (user_id, nyt_game_id)
    where j.generation = job_generation for update of g;
  if not found then return false; end if;

  -- Read again after taking the lock in case the job changed while we waited.
  select * into job from crosscheck_analysis_jobs where generation = job_generation;
  if not found then return false; end if;
  if job_sequence <= job.sequence then return true; end if;
  if job.state <> 'running' or job.expires_at <= now() or job_sequence <> job.sequence + 1 then
    return false;
  end if;

  if job_status <> 'failed' then
    perform save_crossplay_analysis(job.user_id, job.nyt_game_id, version, snapshot);
  end if;
  update crosscheck_analysis_jobs set state = job_status, sequence = job_sequence, expires_at = now() + interval '90 seconds'
    where generation = job_generation;
  return true;
end;
$$;

create function public.release_crosscheck_hosted_analysis(job_generation uuid)
returns void language plpgsql set search_path = public as $$
begin
  perform 1 from crossplay_games g join crosscheck_analysis_jobs j using (user_id, nyt_game_id)
    where j.generation = job_generation for update of g;
  -- A callback may have arrived while the HTTP dispatch response timed out.
  update crosscheck_analysis_jobs set state = 'failed'
    where generation = job_generation and state = 'running' and sequence = 0;
end;
$$;

create function public.reset_crosscheck_hosted_analysis(account_id uuid, game_id text)
returns void language plpgsql set search_path = public as $$
begin
  perform 1 from crossplay_games where user_id = account_id and nyt_game_id = game_id for update;
  delete from crosscheck_analysis_jobs where user_id = account_id and nyt_game_id = game_id;
  delete from game_analyses where user_id = account_id and nyt_game_id = game_id;
end;
$$;

revoke all on function public.claim_crosscheck_hosted_analysis(uuid, text, integer, text, boolean) from public, anon, authenticated;
revoke all on function public.save_crosscheck_hosted_analysis(uuid, integer, text, text, jsonb) from public, anon, authenticated;
revoke all on function public.release_crosscheck_hosted_analysis(uuid) from public, anon, authenticated;
revoke all on function public.reset_crosscheck_hosted_analysis(uuid, text) from public, anon, authenticated;
grant execute on function public.claim_crosscheck_hosted_analysis(uuid, text, integer, text, boolean) to service_role;
grant execute on function public.save_crosscheck_hosted_analysis(uuid, integer, text, text, jsonb) to service_role;
grant execute on function public.release_crosscheck_hosted_analysis(uuid) to service_role;
grant execute on function public.reset_crosscheck_hosted_analysis(uuid, text) to service_role;
