-- Painel do Aleluia!: uma função que devolve SÓ agregados.
-- Rodar uma vez no Supabase (SQL Editor). Pode rodar de novo para atualizar.
--
-- O que NÃO sai daqui: e-mail, nome, foto, id de conta, código de aparelho,
-- texto do "Reportar problema", nome de lista, título de canto adicionado,
-- nome de equipe. Só contagens.
--
-- Só a chave de serviço (service_role) pode chamar: anon e authenticated não.

create or replace function public.painel_dados()
returns jsonb
language sql
stable
security definer
set search_path = public, auth, pg_temp
as $$
with
hoje as (select (now() at time zone 'America/Sao_Paulo')::date as d),

-- Uso do app ---------------------------------------------------------------
uso as (select * from public.uso_app),
uso_dia as (   -- aparelhos ativos por dia e plataforma
  select dia, plataforma, count(distinct aparelho) aparelhos
  from uso where evento = 'app_aberto' group by 1, 2),
uso_semana as (
  select date_trunc('week', dia)::date semana, plataforma, count(distinct aparelho) aparelhos
  from uso group by 1, 2),
uso_mes as (
  select date_trunc('month', dia)::date mes, plataforma, count(distinct aparelho) aparelhos
  from uso group by 1, 2),
janelas as (select unnest(array[7, 30, 90, 3650]) n),
uso_janela as (  -- aparelhos distintos nas janelas do filtro de período e na anterior
  select j.n janela, 'atual' periodo, u.plataforma, count(distinct u.aparelho) aparelhos
  from janelas j cross join hoje h join uso u on u.dia > h.d - j.n and u.dia <= h.d
  group by 1, 2, 3
  union all
  select j.n, 'anterior', u.plataforma, count(distinct u.aparelho)
  from janelas j cross join hoje h join uso u on u.dia > h.d - 2 * j.n and u.dia <= h.d - j.n
  group by 1, 2, 3),
uso_versao as (  -- versão mais recente de cada aparelho nos últimos 7 dias
  select versao, plataforma, count(*) aparelhos from (
    select distinct on (aparelho) aparelho, versao, plataforma
    from uso, hoje where dia > hoje.d - 7 order by aparelho, dia desc) x
  group by 1, 2),
uso_evento as (
  select dia, plataforma, evento, alvo, sum(quantidade)::int qtd
  from uso
  group by 1, 2, 3, 4),

-- Contas ------------------------------------------------------------------
contas as (
  select (created_at at time zone 'America/Sao_Paulo')::date dia, count(*) n
  from auth.users group by 1),
contas_login as (
  select count(*) filter (where last_sign_in_at > now() - interval '30 days') ativas_30d,
         count(*) total
  from auth.users),

-- Listas (sync_items) ----------------------------------------------------
listas as (
  select s.user_id, s.id,
         coalesce((s.data->>'created_at')::timestamptz, s.updated_at) criada,
         s.data
  from public.sync_items s where s.kind = 'list' and s.data is not null),
listas_linha as (   -- uma linha por lista, sem dono e sem nome
  select (criada at time zone 'America/Sao_Paulo')::date dia,
         jsonb_array_length(coalesce(data->'items', '[]')) itens,
         (data ? 'team' and data->>'team' is not null) equipe
  from listas),
listas_por_conta as (
  select listas, count(*) contas from (select user_id, count(*) listas from listas group by 1) x group by 1),
listas_mes as (
  select date_trunc('month', criada at time zone 'America/Sao_Paulo')::date mes,
         count(*) listas, count(distinct user_id) contas
  from listas group by 1),
itens as (
  select (l.criada at time zone 'America/Sao_Paulo')::date dia,
         case when i ? 'song' then 'song' when i ? 'user' then 'user' else 'text' end tipo,
         (i->>'song')::int song, i->>'text' texto,
         coalesce((i->>'semi')::int, 0) semi
  from listas l, jsonb_array_elements(coalesce(l.data->'items', '[]')) i),
itens_agg as (
  select dia, tipo, song, texto, semi, count(*) n from itens group by 1, 2, 3, 4, 5),

-- Cantos adicionados fora do livro -----------------------------------------
adicionados as (
  select date_trunc('month', updated_at at time zone 'America/Sao_Paulo')::date mes,
         count(*) cantos, count(distinct user_id) contas
  from public.sync_items where kind = 'song' and data is not null group by 1),

-- Equipes -----------------------------------------------------------------
equipes as (
  select t.id, (t.created_at at time zone 'America/Sao_Paulo')::date dia,
         (select count(*) from public.team_members m where m.team_id = t.id) membros,
         (select count(*) from public.shared_lists l where l.team_id = t.id and l.data is not null) listas
  from public.teams t),

-- Problemas relatados (sem o texto) ----------------------------------------
problemas as (
  select (criado at time zone 'America/Sao_Paulo')::date dia, plataforma, versao,
         coalesce(nullif(tipo, ''), 'Sem tipo') tipo, canto, count(*) n
  from public.problemas group by 1, 2, 3, 4, 5)

select jsonb_build_object(
  'gerado', now(),
  'hoje', (select d from hoje),
  'uso_dia',      coalesce((select jsonb_agg(x) from uso_dia x), '[]'),
  'uso_semana',   coalesce((select jsonb_agg(x) from uso_semana x), '[]'),
  'uso_mes',      coalesce((select jsonb_agg(x) from uso_mes x), '[]'),
  'uso_janela',   coalesce((select jsonb_agg(x) from uso_janela x), '[]'),
  'uso_versao',   coalesce((select jsonb_agg(x) from uso_versao x), '[]'),
  'uso_evento',   coalesce((select jsonb_agg(x) from uso_evento x), '[]'),
  'contas_dia',   coalesce((select jsonb_agg(x) from contas x), '[]'),
  'contas',       (select to_jsonb(x) from contas_login x),
  'listas',       coalesce((select jsonb_agg(x) from listas_linha x), '[]'),
  'listas_mes',   coalesce((select jsonb_agg(x) from listas_mes x), '[]'),
  'listas_por_conta', coalesce((select jsonb_agg(x) from listas_por_conta x), '[]'),
  'contas_com_lista', (select count(distinct user_id) from listas),
  'itens',        coalesce((select jsonb_agg(x) from itens_agg x), '[]'),
  'contas_adicionaram', (select count(distinct user_id) from public.sync_items where kind = 'song' and data is not null),
  'adicionados',  coalesce((select jsonb_agg(x) from adicionados x), '[]'),
  'equipes',      coalesce((select jsonb_agg(jsonb_build_object('dia', dia, 'membros', membros, 'listas', listas)) from equipes), '[]'),
  'problemas',    coalesce((select jsonb_agg(x) from problemas x), '[]'),
  'site',         coalesce((select jsonb_agg(x) from public.site_eventos x), '[]')
);
$$;

revoke all on function public.painel_dados() from public, anon, authenticated;
grant execute on function public.painel_dados() to service_role;
