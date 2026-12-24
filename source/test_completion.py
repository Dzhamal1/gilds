import unittest,completion
class CompletionTest(unittest.TestCase):
 def test_fund(self):
  v={'exposure':'100','paid':'10','levels':[{'limit':'100','contribution':'20'},{'limit':None,'contribution':'50'}]}
  self.assertEqual(completion.fund({'vv':v,'odo':v})['vv'],{'level':1,'additional':'10'})
  v['exposure']='101';self.assertEqual(completion.fund({'vv':v,'odo':v})['odo']['level'],2)
  v['paid']='NaN';self.assertRaises(ValueError,completion.fund,{'vv':v,'odo':v})
 def test_denial(self):
  self.assertRaises(PermissionError,completion.require,{'role':'member'},{'cc'})
