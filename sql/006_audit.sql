-- Автор операции передаётся только на время транзакции.
CREATE FUNCTION log_change() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
    INSERT INTO audit_log (employee_id, table_name, record_id, action, old_data, new_data)
    VALUES (current_setting('app.employee_id')::integer, TG_TABLE_NAME,
            coalesce(NEW.id, OLD.id), TG_OP, to_jsonb(OLD), to_jsonb(NEW));
    RETURN NULL; -- AFTER уже не изменяет записанную строку
END;
$$;

CREATE TRIGGER audit_orders AFTER INSERT OR UPDATE OR DELETE ON orders
FOR EACH ROW EXECUTE FUNCTION log_change();

CREATE TRIGGER audit_editions AFTER INSERT OR UPDATE OR DELETE ON editions
FOR EACH ROW EXECUTE FUNCTION log_change();
