CREATE TABLE authors (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> '')
);

CREATE TABLE genres (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (btrim(name) <> '')
);

CREATE TABLE works (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title text NOT NULL CHECK (btrim(title) <> ''),
    description text
);

CREATE TABLE work_authors (
    work_id integer REFERENCES works ON DELETE CASCADE ON UPDATE RESTRICT,
    author_id integer REFERENCES authors ON DELETE RESTRICT ON UPDATE RESTRICT,
    PRIMARY KEY (work_id, author_id)
);

CREATE TABLE work_genres (
    work_id integer REFERENCES works ON DELETE CASCADE ON UPDATE RESTRICT,
    genre_id integer REFERENCES genres ON DELETE RESTRICT ON UPDATE RESTRICT,
    PRIMARY KEY (work_id, genre_id)
);

-- В ISBN-13 цифры имеют чередующиеся веса 1 и 3.
-- Сумма с учётом последней (контрольной) цифры должна делиться на 10.
CREATE FUNCTION valid_isbn(code text) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE STRICT AS $$
DECLARE
    total integer := 0;
    weight integer := 1;
BEGIN
    IF code !~ '^(978|979)[0-9]{10}$' THEN
        RETURN false;
    END IF;
    FOR i IN 1..13 LOOP
        total := total + substr(code, i, 1)::integer * weight;
        weight := 4 - weight;
    END LOOP;
    RETURN total % 10 = 0;
END;
$$;

CREATE TABLE editions (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    work_id integer NOT NULL REFERENCES works ON DELETE RESTRICT ON UPDATE RESTRICT,
    isbn varchar(13) NOT NULL UNIQUE CHECK (valid_isbn(isbn)),
    publisher text NOT NULL CHECK (btrim(publisher) <> ''),
    publication_year smallint NOT NULL CHECK (publication_year BETWEEN 1 AND 9999),
    shelf text,
    price numeric(12,2) NOT NULL CHECK (price >= 0 AND price <> 'NaN'),
    stock integer NOT NULL DEFAULT 0 CHECK (stock >= 0),
    active boolean NOT NULL DEFAULT true
);

-- Сотрудник сохраняется в истории, даже если его доступ отключён.
CREATE TABLE employees (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> '')
);

CREATE TABLE accounts (
    employee_id integer PRIMARY KEY REFERENCES employees ON DELETE RESTRICT ON UPDATE RESTRICT,
    login text NOT NULL UNIQUE CHECK (btrim(login) <> ''),
    password_hash text NOT NULL CHECK (password_hash <> ''),
    role text NOT NULL CHECK (role IN ('admin', 'seller')),
    active boolean NOT NULL DEFAULT true
);

CREATE TABLE suppliers (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (btrim(name) <> '')
);

CREATE TABLE receipts (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    supplier_id integer NOT NULL REFERENCES suppliers ON DELETE RESTRICT ON UPDATE RESTRICT,
    employee_id integer NOT NULL REFERENCES employees ON DELETE RESTRICT ON UPDATE RESTRICT,
    received_at timestamptz NOT NULL DEFAULT current_timestamp
);

CREATE TABLE receipt_items (
    receipt_id integer REFERENCES receipts ON DELETE RESTRICT ON UPDATE RESTRICT,
    edition_id integer REFERENCES editions ON DELETE RESTRICT ON UPDATE RESTRICT,
    quantity integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (receipt_id, edition_id)
);

-- Продажа с полки сразу закрывается. При резерве сохраняем имя и срок.
CREATE TABLE orders (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_by integer NOT NULL REFERENCES employees ON DELETE RESTRICT ON UPDATE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT current_timestamp,
    status text NOT NULL CHECK (status IN ('reserved', 'issued', 'cancelled')),
    customer_name text,
    expires_at timestamptz,
    closed_by integer REFERENCES employees ON DELETE RESTRICT ON UPDATE RESTRICT,
    closed_at timestamptz,

    CONSTRAINT order_completion CHECK (
        (status = 'reserved' AND closed_at IS NULL AND closed_by IS NULL)
        OR
        (status IN ('issued', 'cancelled') AND closed_by IS NOT NULL
            AND closed_at IS NOT NULL AND closed_at >= created_at)
    ),
    CONSTRAINT sale_or_reservation CHECK (
        (expires_at IS NULL AND customer_name IS NULL
            AND status = 'issued' AND closed_by = created_by AND closed_at = created_at)
        OR
        (expires_at IS NOT NULL AND expires_at > created_at
            AND customer_name IS NOT NULL AND btrim(customer_name) <> ''
            AND (closed_at IS NULL OR closed_at < expires_at))
    )
);

CREATE TABLE order_items (
    order_id integer REFERENCES orders ON DELETE RESTRICT ON UPDATE RESTRICT,
    edition_id integer REFERENCES editions ON DELETE RESTRICT ON UPDATE RESTRICT,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(12,2) NOT NULL CHECK (unit_price >= 0 AND unit_price <> 'NaN'),
    PRIMARY KEY (order_id, edition_id)
);

CREATE TABLE audit_log (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    employee_id integer NOT NULL REFERENCES employees ON DELETE RESTRICT ON UPDATE RESTRICT,
    changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    table_name text NOT NULL,
    record_id integer NOT NULL,
    action text NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE')),
    old_data jsonb,
    new_data jsonb
);
