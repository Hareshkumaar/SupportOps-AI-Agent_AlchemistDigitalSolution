begin;
create table if not exists customers (
 id text primary key, name text not null, email text unique not null, tier text not null,
 demo boolean not null default false
);
create table if not exists orders (
 id integer primary key, customer_id text not null references customers, item text not null,
 amount numeric(12,2) not null check(amount >= 0),
 status text not null check(status in ('pending','shipped','delivered','disputed','cancelled')),
 delivery_date date, shipping_address text,
 check(status <> 'delivered' or delivery_date is not null)
);
create table if not exists tickets (
 id uuid primary key default gen_random_uuid(), customer_id text not null references customers,
 request_id uuid not null, request text not null, decision text not null default '',
 status text not null default 'processing' check(status in
 ('processing','resolved','refused','pending approval','approved','rejected','escalated','error')),
 created_at timestamptz not null default now(), unique(customer_id,request_id)
);
create table if not exists action_logs (
 id bigint generated always as identity primary key, ticket_id uuid not null references tickets,
 tool text not null, arguments jsonb not null, result jsonb not null,
 reason text not null, created_at timestamptz not null default now()
);
create index if not exists logs_ticket on action_logs(ticket_id,id);
create table if not exists approvals (
 id uuid primary key default gen_random_uuid(), ticket_id uuid unique not null references tickets,
 order_id integer not null references orders, tool text not null check(tool in ('issue_refund','cancel_order')),
 arguments jsonb not null, reason text not null, summary text not null,
 status text not null default 'pending' check(status in ('pending','approved','rejected','refused')),
 created_at timestamptz not null default now(), decided_at timestamptz
);
create table if not exists refunds (
 id uuid primary key default gen_random_uuid(), ticket_id uuid unique not null references tickets,
 order_id integer not null references orders, amount numeric(12,2) not null check(amount > 0),
 created_at timestamptz not null default now()
);
create table if not exists refund_requests (
 ticket_id uuid primary key references tickets, customer_id text not null references customers,
 created_at timestamptz not null default now()
);
create index if not exists requests_customer_time on refund_requests(customer_id,created_at);
create table if not exists escalations (
 ticket_id uuid primary key references tickets, order_id integer references orders,
 summary text not null, priority text not null check(priority in ('normal','high')),
 closed_at timestamptz
);
create unique index if not exists open_order_escalation on escalations(order_id) where closed_at is null;
create table if not exists rate_limits (
 bucket text primary key, started_at timestamptz not null default now(), hits int not null
);
alter table customers enable row level security;
alter table orders enable row level security;
alter table tickets enable row level security;
alter table action_logs enable row level security;
alter table approvals enable row level security;
alter table refunds enable row level security;
alter table refund_requests enable row level security;
alter table escalations enable row level security;
alter table rate_limits enable row level security;
-- RLS covers row operations. Remove any broad Supabase default table grants as well.
do $$
declare role_name text;
begin
 foreach role_name in array array['anon','authenticated'] loop
  if exists(select 1 from pg_roles where rolname=role_name) then
   execute format('revoke all on customers,orders,tickets,action_logs,approvals,refunds,refund_requests,escalations,rate_limits from %I',role_name);
  end if;
 end loop;
 if exists(select 1 from pg_roles where rolname='service_role') then
  grant select on customers to service_role;
 end if;
end $$;
commit;
