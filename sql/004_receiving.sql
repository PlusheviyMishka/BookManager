GRANT INSERT (supplier_id, employee_id) ON receipts TO book_app;

CREATE FUNCTION receive_item(p_receipt integer, p_isbn text, p_quantity integer)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    book_id integer;
BEGIN
    SELECT id INTO book_id FROM editions WHERE isbn = p_isbn;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Неизвестный ISBN %', p_isbn;
    END IF;

    INSERT INTO receipt_items (receipt_id, edition_id, quantity)
    VALUES (p_receipt, book_id, p_quantity);

    UPDATE editions SET stock = stock + p_quantity WHERE id = book_id;
END;
$$;

REVOKE EXECUTE ON FUNCTION receive_item(integer, text, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION receive_item(integer, text, integer) TO book_app;
