-- Teacher remarks on score cards: one saved note per student per academic
-- year. Teacher-only by design — students never see this table.
create table public.student_remarks (
  id bigint generated always as identity primary key,
  student_id bigint not null references public.students(id) on delete cascade,
  academic_year text not null check (length(academic_year) between 4 and 12),
  remark text not null check (length(btrim(remark)) between 1 and 2000),
  updated_at timestamptz not null default now(),
  unique (student_id, academic_year)
);
alter table public.student_remarks enable row level security;
create policy student_remarks_teacher on public.student_remarks
  for all using (public.is_teacher()) with check (public.is_teacher());
grant select, insert, update, delete on public.student_remarks to authenticated;

-- Empty remark deletes the row (the "clear" path); otherwise upsert.
-- Runs as the definer so the teacher gate is enforced even though the table
-- policy would also allow it.
create or replace function public.save_student_remark(p_student_id bigint,
                                                      p_academic_year text,
                                                      p_remark text)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if not public.is_teacher() then
    raise insufficient_privilege using message = 'Not authorized';
  end if;
  if not exists (select 1 from public.students where id = p_student_id) then
    raise exception 'Unknown student';
  end if;
  if btrim(coalesce(p_academic_year, '')) = ''
     or length(btrim(p_academic_year)) > 12 then
    raise exception 'Invalid academic year';
  end if;
  if btrim(coalesce(p_remark, '')) = '' then
    delete from public.student_remarks
     where student_id = p_student_id and academic_year = btrim(p_academic_year);
    return;
  end if;
  if length(btrim(p_remark)) > 2000 then
    raise exception 'Remark is too long';
  end if;
  insert into public.student_remarks (student_id, academic_year, remark)
  values (p_student_id, btrim(p_academic_year), btrim(p_remark))
  on conflict (student_id, academic_year)
    do update set remark = excluded.remark, updated_at = now();
end $$;
grant execute on function public.save_student_remark(bigint, text, text) to authenticated;
