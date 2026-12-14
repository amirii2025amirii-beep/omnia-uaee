import unittest
from omnia_dev_engine.v3_generated.omnia_build_reporter import describe_module

class GeneratedModuleTest(unittest.TestCase):
    def test_contract(self):
        result = describe_module()
        self.assertEqual(result['name'], 'omnia_build_reporter')
        self.assertFalse(result['verified'])

if __name__ == '__main__':
    unittest.main()
