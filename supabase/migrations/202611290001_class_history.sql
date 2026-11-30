-- Class-per-year history (owner decision: the academic year starts 1 April).
-- A history row states which class a student was in at the START of an
-- academic year; students.class_level keeps holding the current class, so
-- every existing read path is untouched.

create table public.student_class_history (
  id bigint generated always as identity primary key,
  student_id bigint not null references public.students(id) on delete cascade,
  class_level smallint not null check (class_level between 1 and 12),
  academic_year text not null check (academic_year ~ '^[0-9]{4}-[0-9]{2}$'),
  recorded_date date not null default current_date,
  unique (student_id, academic_year)
);
create index student_class_history_student_idx
  on public.student_class_history (student_id);

alter table public.student_class_history enable row level security;
create policy history_read on public.student_class_history for select to authenticated
  using (public.is_teacher() or student_id = public.current_student_id());
create policy history_write on public.student_class_history for insert to authenticated
  using (public.is_teacher()) with check (public.is_teacher());
create policy history_update on public.student_class_history for update to authenticated
  using (public.is_teacher()) with check (public.is_teacher());
grant select, insert, update on public.student_class_history to authenticated;
grant usage, select on sequence public.student_class_history_id_seq to authenticated;

-- Promotion marker: at most one "Promote all" run per academic year.
-- Written only by the promote function (security definer), read by teachers.
create table public.promotions (
  academic_year text primary key check (academic_year ~ '^[0-9]{4}-[0-9]{2}$'),
  promoted_at date not null default current_date
);
alter table public.promotions enable row level security;
create policy promotions_read on public.promotions for select to authenticated
  using (public.is_teacher());
grant select on public.promotions to authenticated;

-- Session boundary shared by SQL and Python: the year runs 1 April -> 31 March.
create or replace function public.academic_year(p_day date) returns text
language sql immutable as $$
  select case
    when (extract(month from p_day), extract(day from p_day)) >= (4, 1)
      then to_char(p_day, 'YYYY') || '-' ||
           right(to_char(p_day + interval '1 year', 'YYYY'), 2)
    else to_char(p_day - interval '1 year', 'YYYY') || '-' ||
         right(to_char(p_day, 'YYYY'), 2)
  end;
$$;
