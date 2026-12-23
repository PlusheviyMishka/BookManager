-- Физический остаток изменяют только функции поставки, продажи и выдачи.
GRANT INSERT (work_id, isbn, publisher, publication_year, shelf, price),
      UPDATE (work_id, isbn, publisher, publication_year, shelf, price, active),
      DELETE ON editions TO book_app;
GRANT INSERT, UPDATE (title, description), DELETE ON works TO book_app;
GRANT INSERT, UPDATE (name), DELETE ON authors, suppliers TO book_app;
GRANT INSERT, DELETE ON work_authors, work_genres TO book_app;
GRANT SELECT ON audit_log TO book_app;
