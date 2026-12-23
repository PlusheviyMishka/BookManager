-- 1. Текущее подключение
SELECT current_database(), current_user;

-- 2. Издания одного произведения
SELECT w.title, e.isbn, e.publisher, e.price, e.stock
FROM editions e
JOIN works w ON w.id = e.work_id
WHERE w.title = 'Мастер и Маргарита'
ORDER BY e.id;

-- 3. Цена при оформлении заказа и текущая цена в каталоге
SELECT i.order_id, w.title, i.quantity, i.unit_price, e.price AS current_price
FROM order_items i
JOIN editions e ON e.id = i.edition_id
JOIN works w ON w.id = e.work_id
WHERE i.order_id IN (601, 604)
ORDER BY i.order_id, e.id;

-- 4. Действующие резервы первого издания
SELECT reserved FROM availability WHERE edition_id = 1;

-- 5. Поставки первого издания
SELECT r.id, r.received_at, s.name AS supplier, i.quantity
FROM receipts r
JOIN suppliers s ON s.id = r.supplier_id
JOIN receipt_items i ON i.receipt_id = r.id
WHERE i.edition_id = 1;

-- 6. Остатки двух изданий из сценария Orders.test_rollback
SELECT edition_id, stock, reserved, available
FROM availability
WHERE edition_id IN (1, 7)
ORDER BY edition_id;

-- 7. Поиск по ISBN
SELECT w.title, e.isbn, e.price, a.stock, a.reserved, a.available
FROM editions e
JOIN works w ON w.id = e.work_id
JOIN availability a ON a.edition_id = e.id
WHERE e.isbn = '9785000000007';

-- 8. Выручка за текущий месяц по выданным заказам
SELECT coalesce(sum(i.quantity * i.unit_price), 0) AS live_revenue
FROM orders o JOIN order_items i ON i.order_id = o.id
WHERE o.status = 'issued'
  AND o.closed_at >= date_trunc('month', current_date)
  AND o.closed_at < date_trunc('month', current_date) + interval '1 month';

-- 9. Выручка за тот же месяц на момент последнего обновления сводки
SELECT coalesce(sum(revenue), 0) AS saved_revenue, max(refreshed_at) AS refreshed_at
FROM monthly_sales
WHERE month = date_trunc('month', current_date)::date;

-- 10. История изменения цены первого издания
SELECT l.changed_at, e.name, l.old_data->>'price' AS old_price,
       l.new_data->>'price' AS new_price
FROM audit_log l JOIN employees e ON e.id = l.employee_id
WHERE l.table_name = 'editions' AND l.record_id = 1
  AND l.old_data->>'price' IS DISTINCT FROM l.new_data->>'price'
ORDER BY l.id DESC;
