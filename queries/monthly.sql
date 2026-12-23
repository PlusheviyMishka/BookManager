-- Дополнительный месяц нужен для сравнения в первой строке отчёта.
WITH calendar AS (
    SELECT generate_series(%s::date - interval '1 month', %s::date - interval '1 month',
                           interval '1 month')::date AS month
), totals AS (
    SELECT c.month, coalesce(sum(m.sold), 0) AS sold, coalesce(sum(m.revenue), 0) AS revenue
    FROM calendar c LEFT JOIN monthly_sales m ON m.month = c.month
    GROUP BY c.month
), changes AS (
    SELECT month, sold, revenue, lag(revenue) OVER (ORDER BY month) AS previous
    FROM totals
)
SELECT month, sold, revenue, previous, revenue - previous AS difference
FROM changes
WHERE previous IS NOT NULL
ORDER BY month;
