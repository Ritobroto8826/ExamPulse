-- Offline students (owner choice A): roster rows without a sign-in account.
-- Their marks already flow into every dashboard — score_details never joins
-- profiles — so this only removes the email blocker and teaches the two
-- account-joining queries about account-less students.

-- NULL satisfies the existing CHECK (SQL treats NULL as satisfied) and
-- UNIQUE (Postgres treats NULLs as distinct), so only NOT NULL must go.
alter table public.students alter column email drop not null;

-- Teacher-gated creation of an account-less student.
create or replace function public.add_offline_student(p_name text, p_batch text, p_class_level integer)
returns bigint language plpgsql security definer set search_path = '' as $$
declare sid bigint;
begin
  if not public.is_teacher() then
    raise insufficient_privilege using message = 'Not authorized';
  end if;
  if btrim(coalesce(p_name, '')) = '' or length(btrim(p_name)) > 120
     or btrim(coalesce(p_batch, '')) = '' or length(btrim(p_batch)) > 80
     or p_class_level is null or p_class_level < 1 or p_class_level > 12 then
    raise exception 'Valid name, batch and class required';
  end if;
  insert into public.students(name, batch, class_level)
  values (btrim(p_name), btrim(p_batch), p_class_level)
  returning id into sid;
  return sid;
end $$;
grant execute on function public.add_offline_student(text, text, integer) to authenticated;

-- Comparison: keep active account students AND account-less (offline) ones;
-- disabled accounts stay hidden; students stay scoped to their own class
-- (both filters live in WHERE, after all joins).
create or replace function public.exam_comparison(p_exam_id bigint, p_subject_id bigint default null,
                                       p_topic_id bigint default null)
returns table(student_id bigint, student_name text, batch text, score numeric, topic_count bigint)
language plpgsql stable security definer set search_path = '' as $$
declare v_class smallint;
begin
  if not public.is_active() then raise insufficient_privilege using message = 'Not authorized'; end if;
  if not public.is_teacher() then
    select s.class_level into v_class
      from public.students s where s.id = public.current_student_id();
  end if;
  return query
  select st.id, st.name, st.batch, m.mark, coalesce(m.n, 0::bigint)
  from public.students st
  left join public.profiles p on p.student_id = st.id
  left join (
    select s.student_id as sid, avg(s.score) as mark, count(distinct s.topic_id) as n
    from public.scores s where s.exam_id = p_exam_id
      and (p_subject_id is null or s.subject_id = p_subject_id)
      and (p_topic_id is null or s.topic_id = p_topic_id)
    group by s.student_id
  ) m on m.sid = st.id
  where (p.id is null or p.active)
    and (v_class is null or st.class_level = v_class)
  order by m.mark desc nulls last, st.name, st.id;
end;
$$;

-- Promote all: account-less students move up too (a graduate step with no
-- profile to disable is a harmless no-op on the profiles table).
create or replace function public.promote_all_students()
returns jsonb language plpgsql security definer as $$
declare
  v_year text := public.academic_year(current_date);
  v_moved int := 0;
  v_graduated int := 0;
  r record;
begin
  if not public.is_teacher() then
    raise insufficient_privilege using message = 'Not authorized';
  end if;
  if exists (select 1 from public.promotions where academic_year = v_year) then
    return jsonb_build_object(
      'promoted', false,
      'reason', format('Students have already been promoted for %s.', v_year));
  end if;
  for r in
    select s.id, s.class_level
      from public.students s
      left join public.profiles p on p.student_id = s.id
     where p.id is null or (p.role = 'student' and p.active)
       for update of s
  loop
    insert into public.student_class_history (student_id, class_level, academic_year)
    values (r.id, r.class_level, v_year)
    on conflict (student_id, academic_year)
      do update set class_level = excluded.class_level;
    if r.class_level >= 10 then
      update public.profiles set active = false where student_id = r.id;
      v_graduated := v_graduated + 1;
    else
      update public.students set class_level = r.class_level + 1 where id = r.id;
      v_moved := v_moved + 1;
    end if;
  end loop;
  insert into public.promotions (academic_year) values (v_year);
  return jsonb_build_object('promoted', true, 'year', v_year,
                            'moved', v_moved, 'graduated', v_graduated);
end $$;
