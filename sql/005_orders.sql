-- Просроченный заказ больше не занимает экземпляры.
CREATE VIEW pickup_queue AS
SELECT * FROM orders
WHERE status = 'reserved' AND expires_at > clock_timestamp();

CREATE VIEW availability AS
SELECT e.id AS edition_id, e.stock,
       coalesce(r.qty, 0) AS reserved,
       e.stock - coalesce(r.qty, 0) AS available
FROM editions e
LEFT JOIN (
    SELECT i.edition_id, sum(i.quantity) AS qty
    FROM order_items i JOIN pickup_queue q ON q.id = i.order_id
    GROUP BY i.edition_id
) r ON r.edition_id = e.id;

GRANT SELECT ON availability, pickup_queue TO book_app;

CREATE FUNCTION place_order(
    seller integer, books integer[], amounts integer[],
    buyer text DEFAULT NULL, contact text DEFAULT NULL, deadline timestamptz DEFAULT NULL
) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    number integer;
    placed timestamptz;
    item record;
    free_qty integer;
BEGIN
    IF coalesce(cardinality(books), 0) = 0 OR cardinality(books) IS DISTINCT FROM cardinality(amounts) THEN
        RAISE EXCEPTION 'Проверьте состав заказа';
    END IF;
    PERFORM set_config('app.employee_id', seller::text, true);

    -- Порядок блокировок не зависит от порядка добавления книг в корзину.
    PERFORM id FROM editions WHERE id = ANY(books) ORDER BY id FOR UPDATE;
    placed := clock_timestamp();

    IF buyer IS NULL THEN
        IF contact IS NOT NULL OR deadline IS NOT NULL THEN
            RAISE EXCEPTION 'Для бронирования укажите имя';
        END IF;
        INSERT INTO orders (created_by, created_at, status, closed_by, closed_at)
        VALUES (seller, placed, 'issued', seller, placed) RETURNING id INTO number;
    ELSE
        IF btrim(buyer) = '' OR deadline <= placed THEN
            RAISE EXCEPTION 'Проверьте имя и срок бронирования';
        END IF;
        INSERT INTO orders (created_by, created_at, status, customer_name, phone, expires_at)
        VALUES (seller, placed, 'reserved', buyer, contact, coalesce(deadline, placed + interval '3 days'))
        RETURNING id INTO number;
    END IF;

    FOR item IN SELECT * FROM unnest(books, amounts) AS line(book_id, qty) LOOP
        SELECT a.available INTO free_qty
        FROM availability a JOIN editions e ON e.id = a.edition_id
        WHERE e.id = item.book_id AND e.active;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Издание % недоступно', item.book_id;
        END IF;
        IF item.qty > free_qty THEN
            RAISE EXCEPTION 'Издание % доступно в количестве %', item.book_id, free_qty;
        END IF;
        INSERT INTO order_items (order_id, edition_id, quantity, unit_price)
        SELECT number, id, item.qty, price FROM editions WHERE id = item.book_id;
        IF buyer IS NULL THEN
            UPDATE editions SET stock = stock - item.qty WHERE id = item.book_id;
        END IF;
    END LOOP;
    RETURN number;
END;
$$;

-- Выдача и отмена. Заказ и его издания блокируются до конца транзакции.
CREATE FUNCTION finish_order(seller integer, number integer, result text)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    doc orders%ROWTYPE;
    finished timestamptz;
BEGIN
    PERFORM set_config('app.employee_id', seller::text, true);
    SELECT * INTO doc FROM orders WHERE id = number FOR UPDATE;
    IF NOT FOUND OR doc.status <> 'reserved' THEN
        RAISE EXCEPTION 'Активный резерв не найден';
    END IF;
    IF result NOT IN ('issued', 'cancelled') THEN
        RAISE EXCEPTION 'Выберите выдачу или отмену';
    END IF;

    PERFORM e.id FROM editions e JOIN order_items i ON i.edition_id = e.id
    WHERE i.order_id = number ORDER BY e.id FOR UPDATE OF e;
    finished := clock_timestamp();
    IF doc.expires_at <= finished THEN
        RAISE EXCEPTION 'Срок резерва истёк';
    END IF;

    UPDATE orders SET status = result, closed_by = seller, closed_at = finished
    WHERE id = number;
    IF result = 'issued' THEN
        UPDATE editions e SET stock = e.stock - i.quantity
        FROM order_items i WHERE i.order_id = number AND e.id = i.edition_id;
    END IF;
END;
$$;

REVOKE EXECUTE ON FUNCTION place_order, finish_order FROM PUBLIC;
GRANT EXECUTE ON FUNCTION place_order, finish_order TO book_app;
GRANT INSERT, UPDATE (name), DELETE ON genres TO book_app;
