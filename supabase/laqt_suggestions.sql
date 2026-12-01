-- فوائد يقترحها زوار «لقط» حتى يقبلها صاحب الموقع أو يردها من لوحة الإدخال.
-- الزائر يضيف فقط (لا يقرأ ولا يعدّل)، والقراءة والقبول والرد عبر الدالة laqt-admin
-- التي تتحقق من مفتاح GitHub لصاحب المستودع.

create table if not exists public.laqt_suggestions (
  id          bigint generated always as identity primary key,
  surah       int  not null check (surah between 1 and 114),
  ayah        int  not null check (ayah between 1 and 286),
  body        text not null check (char_length(body) between 15 and 4000),
  source      text check (char_length(source) <= 300),
  name        text check (char_length(name) <= 100),
  contact     text check (char_length(contact) <= 200),   -- لا يُنشر
  status      text not null default 'new' check (status in ('new', 'accepted', 'rejected')),
  entry_id    int,                                       -- رقم المادة في data/entries بعد القبول
  created_at  timestamptz not null default now(),
  decided_at  timestamptz
);

alter table public.laqt_suggestions enable row level security;

drop policy if exists "laqt visitors add suggestions" on public.laqt_suggestions;
create policy "laqt visitors add suggestions" on public.laqt_suggestions
  for insert to anon, authenticated
  with check (status = 'new' and entry_id is null and decided_at is null);

-- حدّ بسيط من الإغراق: ٣٠ اقتراحًا في الساعة للموقع كله
create or replace function public.laqt_suggestions_limit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from public.laqt_suggestions where created_at > now() - interval '1 hour') >= 30 then
    raise exception 'too many suggestions, try later';
  end if;
  return new;
end $$;
drop trigger if exists laqt_suggestions_limit on public.laqt_suggestions;
create trigger laqt_suggestions_limit before insert on public.laqt_suggestions
  for each row execute function public.laqt_suggestions_limit();

-- للتنبيه (سير عمل GitHub): عدد ما ينتظر وآخر رقم، بلا نص ولا أسماء
create or replace function public.laqt_suggestions_pending()
returns json language sql security definer set search_path = public as $$
  select json_build_object('count', count(*), 'last_id', coalesce(max(id), 0))
  from public.laqt_suggestions where status = 'new';
$$;
revoke all on function public.laqt_suggestions_pending() from public;
grant execute on function public.laqt_suggestions_pending() to anon, authenticated;
revoke all on function public.laqt_suggestions_limit() from public, anon, authenticated;
