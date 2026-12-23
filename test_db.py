import unittest

if __name__ == "__main__":
    from tests.test_basics import Catalog, Migration, Receiving
    from tests.test_orders import Orders
    from tests.test_reports import Reports
    from tests.test_concurrency import Competition
    from tests.test_web import WebCatalog
    from tests.test_workflow import Staff, Counter
    from tests.test_admin import Admin

    unittest.main(verbosity=2)
