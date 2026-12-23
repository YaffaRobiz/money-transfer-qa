-- All amounts are whole cents, so €12.50 is stored as 1250.

create table if not exists users (
  id             integer generated always as identity primary key,
  name           text not null,
  email          text not null unique,
  password_hash  text not null
);

create table if not exists sessions (
  token       text primary key,
  user_id     integer not null references users (id) on delete cascade,
  expires_at  timestamptz not null
);

create sequence if not exists account_number_seq start 1001;

create table if not exists accounts (
  id                     integer generated always as identity primary key,
  user_id                integer not null references users (id) on delete cascade,
  number                 text not null unique default 'ACC-' || nextval('account_number_seq'),
  name                   text not null,
  opening_balance_cents  bigint not null check (opening_balance_cents >= 0),
  balance_cents          bigint not null check (balance_cents >= 0)
);

-- One row per transfer. request_id is chosen by the sender, so sending the
-- same request twice can be recognised.
create table if not exists transfers (
  id               integer generated always as identity primary key,
  user_id          integer not null references users (id) on delete cascade,
  request_id       text not null,
  from_account_id  integer not null references accounts (id) on delete cascade,
  to_account_id    integer not null references accounts (id) on delete cascade,
  amount_cents     bigint not null check (amount_cents > 0),
  created_at       timestamptz not null default now(),
  unique (user_id, request_id)
);

-- Two rows per transfer: a negative one for the sender's account (debit)
-- and a positive one for the receiver's account (credit).
create table if not exists entries (
  id            integer generated always as identity primary key,
  transfer_id   integer not null references transfers (id) on delete cascade,
  account_id    integer not null references accounts (id) on delete cascade,
  amount_cents  bigint not null
);
