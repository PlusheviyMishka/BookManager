-- В очереди выдачи нужны только резервы, новые показываются первыми.
CREATE INDEX orders_reserved_id ON orders (id DESC) WHERE status = 'reserved';

-- Состав поставки имеет PK (receipt_id, edition_id). Для поиска по книге нужен обратный порядок.
CREATE INDEX receipt_edition ON receipt_items (edition_id, receipt_id DESC);

-- Выручка и рейтинг отбирают только выданные заказы по дате завершения.
CREATE INDEX sales_closed ON orders (closed_at) WHERE status = 'issued';
