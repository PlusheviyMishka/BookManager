-- Дата продажи определяется моментом выдачи в часовом поясе магазина.
CREATE MATERIALIZED VIEW monthly_sales AS
SELECT date_trunc('month', o.closed_at AT TIME ZONE 'Europe/Moscow')::date AS month,
       i.edition_id,
       sum(i.quantity) AS sold,
       sum(i.quantity * i.unit_price) AS revenue,
       statement_timestamp() AS refreshed_at
FROM orders o JOIN order_items i ON i.order_id = o.id
WHERE o.status = 'issued'
GROUP BY month, i.edition_id;

GRANT SELECT ON monthly_sales TO book_app;

-- Обновление выполняется с правами владельца только для этого отчёта.
CREATE FUNCTION refresh_monthly_sales() RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW monthly_sales;
END;
$$;

REVOKE EXECUTE ON FUNCTION refresh_monthly_sales() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION refresh_monthly_sales() TO book_app;
