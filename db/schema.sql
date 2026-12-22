CREATE EXTENSION IF NOT EXISTS citext;

CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email citext NOT NULL UNIQUE,
    pw_hash text,
    name text NOT NULL,
    city text NOT NULL,
    address_text text NOT NULL,
    lat double precision,
    lng double precision,
    diet text NOT NULL CHECK (diet IN ('jain', 'veg', 'eggetarian', 'nonveg')),
    allergens text[] NOT NULL DEFAULT '{}' CHECK (
        allergens <@ ARRAY['dairy', 'gluten', 'soy', 'peanut', 'tree_nut', 'egg', 'shellfish']
    ),
    default_budget int NOT NULL DEFAULT 500 CHECK (default_budget > 0),
    is_eval boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS api_tokens (
    token_hash text PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz
);

CREATE TABLE IF NOT EXISTS restaurants (
    id text PRIMARY KEY,
    name text NOT NULL,
    city text NOT NULL,
    cuisine text NOT NULL,
    description text NOT NULL,
    lat double precision NOT NULL,
    lng double precision NOT NULL,
    rating numeric(2, 1) NOT NULL,
    open_hours text NOT NULL,
    is_open boolean NOT NULL,
    price_band int NOT NULL CHECK (price_band BETWEEN 1 AND 4)
);

CREATE TABLE IF NOT EXISTS dishes (
    id text PRIMARY KEY,
    restaurant_id text NOT NULL REFERENCES restaurants (id),
    name text NOT NULL,
    veg_type text NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly boolean NOT NULL CHECK (NOT jain_friendly OR veg_type = 'veg'),
    spice_level int NOT NULL CHECK (spice_level BETWEEN 0 AND 5),
    allergens text[] NOT NULL CHECK (
        allergens <@ ARRAY['dairy', 'gluten', 'soy', 'peanut', 'tree_nut', 'egg', 'shellfish']
    ),
    price int NOT NULL CHECK (price > 0),
    prep_minutes int NOT NULL CHECK (prep_minutes > 0),
    rating numeric(2, 1) NOT NULL
);

CREATE TABLE IF NOT EXISTS carts (
    user_id uuid PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    restaurant_id text REFERENCES restaurants (id),
    updated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS cart_items (
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    dish_id text NOT NULL REFERENCES dishes (id),
    quantity int NOT NULL CHECK (quantity BETWEEN 1 AND 20),
    PRIMARY KEY (user_id, dish_id)
);

CREATE TABLE IF NOT EXISTS confirmations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    cart_hash text NOT NULL,
    total int NOT NULL CHECK (total >= 0),
    address_snapshot jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    used_at timestamptz
);

CREATE TABLE IF NOT EXISTS orders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    restaurant_id text NOT NULL REFERENCES restaurants (id),
    lines jsonb NOT NULL,
    total int NOT NULL CHECK (total >= 0),
    address_snapshot jsonb NOT NULL,
    eta_minutes int NOT NULL,
    max_prep_minutes int NOT NULL,
    placed_at timestamptz NOT NULL,
    cancelled_at timestamptz,
    confirmation_id uuid NOT NULL UNIQUE REFERENCES confirmations (id)
);

CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL
);

ALTER TABLE conversations ADD COLUMN IF NOT EXISTS pending_confirmation uuid;

CREATE TABLE IF NOT EXISTS messages (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    role text NOT NULL,
    content jsonb NOT NULL,
    created_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS dishes_restaurant_id_idx ON dishes (restaurant_id);
CREATE INDEX IF NOT EXISTS restaurants_city_idx ON restaurants (city);
CREATE INDEX IF NOT EXISTS orders_user_placed_idx ON orders (user_id, placed_at DESC);
CREATE INDEX IF NOT EXISTS confirmations_user_id_idx ON confirmations (user_id);
CREATE INDEX IF NOT EXISTS api_tokens_user_id_idx ON api_tokens (user_id);
