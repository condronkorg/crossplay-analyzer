-- Both players of a game follow one hosted job. user_id is the account that
-- started it: the run saves "mine" summaries to that account only.
begin;

lock table public.crosscheck_analysis_jobs in access exclusive mode;

-- Keep a live job if there is one, then a finished one.
delete from public.crosscheck_analysis_jobs j using (
  select generation, row_number() over (
    partition by nyt_game_id
    order by (state = 'running' and expires_at > now()) desc, (state = 'complete') desc, expires_at desc, generation
  ) as place from public.crosscheck_analysis_jobs
) ranked where ranked.generation = j.generation and ranked.place > 1;

alter table public.crosscheck_analysis_jobs drop constraint crosscheck_analysis_jobs_pkey;
alter table public.crosscheck_analysis_jobs add primary key (nyt_game_id);
-- Deleting an account's games still finds its jobs quickly.
create index crosscheck_analysis_jobs_starter_idx on public.crosscheck_analysis_jobs (user_id, nyt_game_id);

-- Claims, hosted saves, and resets of one game run one at a time, whichever
-- player they come from. The lock ends with the transaction.
create function public.lock_crosscheck_game(game_id text)
returns void language sql set search_path = public as $$
  select pg_advisory_xact_lock(hashtextextended('crosscheck:' || game_id, 0));
$$;

create or replace function public.claim_crosscheck_hosted_analysis(
  account_id uuid, game_id text, worker_profile integer, engine_version text, allow_start boolean
) returns jsonb language plpgsql set search_path = public as $$
declare
  job crosscheck_analysis_jobs%rowtype;
begin
  perform lock_crosscheck_game(game_id);
  perform 1 from crossplay_games
    where user_id = account_id and nyt_game_id = game_id and review->>'status' = 'completed';
  if not found then return null; end if;

  select * into job from crosscheck_analysis_jobs where nyt_game_id = game_id;
  if found and (job.state <> 'running' or job.expires_at > now()) then
    return jsonb_build_object('state', job.state, 'profile', job.profile);
  end if;
  if not allow_start then return null; end if;

  insert into crosscheck_analysis_jobs (user_id, nyt_game_id, generation, profile, state, expires_at)
    values (account_id, game_id, gen_random_uuid(), worker_profile, 'running', now() + interval '90 seconds')
    on conflict (nyt_game_id) do update set
      user_id = excluded.user_id, generation = excluded.generation, profile = excluded.profile,
      state = excluded.state, sequence = 0, expires_at = excluded.expires_at
    returning * into job;
  return jsonb_build_object('state', job.state, 'dispatch', true, 'generation', job.generation,
                            'sequence', job.sequence,
                            'stored_analysis', load_crossplay_analysis(account_id, game_id, engine_version));
end;
$$;

create or replace function public.save_crosscheck_hosted_analysis(
  job_generation uuid, job_sequence integer, job_status text, version text, snapshot jsonb
) returns boolean language plpgsql set search_path = public as $$
declare
  job crosscheck_analysis_jobs%rowtype;
begin
  select * into job from crosscheck_analysis_jobs where generation = job_generation;
  if not found then return false; end if;
  perform lock_crosscheck_game(job.nyt_game_id);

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

create or replace function public.release_crosscheck_hosted_analysis(job_generation uuid)
returns void language plpgsql set search_path = public as $$
begin
  perform lock_crosscheck_game(nyt_game_id) from crosscheck_analysis_jobs where generation = job_generation;
  -- A callback may have arrived while the HTTP dispatch response timed out.
  update crosscheck_analysis_jobs set state = 'failed'
    where generation = job_generation and state = 'running' and sequence = 0;
end;
$$;

-- Clears the shared results and stops the job, whoever started it, and clears
-- this account's summaries.
create or replace function public.reset_crosscheck_hosted_analysis(account_id uuid, game_id text)
returns void language plpgsql set search_path = public as $$
begin
  perform lock_crosscheck_game(game_id);
  perform 1 from crossplay_games where user_id = account_id and nyt_game_id = game_id;
  if not found then return; end if;
  delete from crosscheck_analysis_jobs where nyt_game_id = game_id;
  delete from game_analyses where user_id = account_id and nyt_game_id = game_id;
  delete from shared_game_analyses where nyt_game_id = game_id;
end;
$$;

-- A job's progress, for accounts that have the game. An expired job has failed.
create function public.read_crosscheck_hosted_job(account_id uuid, game_id text)
returns jsonb language sql stable set search_path = public as $$
  select jsonb_build_object(
    'state', case when j.state = 'running' and j.expires_at <= now() then 'failed' else j.state end,
    'sequence', j.sequence, 'generation', j.generation)
  from crosscheck_analysis_jobs j
  join crossplay_games g on g.nyt_game_id = j.nyt_game_id and g.user_id = account_id
  where j.nyt_game_id = game_id;
$$;

revoke all on function public.lock_crosscheck_game(text) from public, anon, authenticated;
revoke all on function public.read_crosscheck_hosted_job(uuid, text) from public, anon, authenticated;
grant execute on function public.lock_crosscheck_game(text) to service_role;
grant execute on function public.read_crosscheck_hosted_job(uuid, text) to service_role;

commit;
