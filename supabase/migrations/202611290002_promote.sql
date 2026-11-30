-- Promote all (owner decisions: one run per academic year; Class 10
-- graduates = profiles.active false, marks kept). Returns jsonb instead of
-- raising for the "already promoted" guard so the UI can show a friendly
-- message; non-teachers still get insufficient_privilege.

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
      join public.profiles p on p.student_id = s.id
     where p.role = 'student' and p.active
       for update of s
  loop
    -- Start-of-year record: fill or correct it to the class held until today.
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
grant execute on function public.promote_all_students() to authenticated;
