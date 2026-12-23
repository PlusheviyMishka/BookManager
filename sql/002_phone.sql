ALTER TABLE orders ADD COLUMN phone text;

ALTER TABLE orders ADD CONSTRAINT reservation_phone CHECK (
    phone IS NULL OR (expires_at IS NOT NULL AND phone ~ '^[+][1-9][0-9]{7,14}$')
);
