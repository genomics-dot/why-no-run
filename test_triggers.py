import unittest

from why_no_run import Inconclusive, filter_values


class TriggerTests(unittest.TestCase):
    def test_path_ignore_preserves_unrelated_file(self):
        trigger = {"paths-ignore": ["src/test/**", "README.md"]}
        self.assertEqual(filter_values(trigger, "paths", ["src/test/a/b", "src/main/a"])[2], ["src/main/a"])

    def test_ordered_path_reinclusion(self):
        trigger = {"paths": ["src/**", "!src/gen/**", "src/gen/keep.py"]}
        files = ["src/gen/tmp.py", "src/gen/keep.py", "doc.txt"]
        self.assertEqual(filter_values(trigger, "paths", files)[2], ["src/gen/keep.py"])

    def test_branch_glob_stops_at_slash(self):
        self.assertEqual(filter_values({"branches": ["release/*"]}, "branches", ["release/1", "release/1/test"])[2], ["release/1"])

    def test_unsupported_glob_declines_to_guess(self):
        with self.assertRaises(Inconclusive):
            filter_values({"paths": ["**/*.js"]}, "paths", ["code/example.js"])


if __name__ == "__main__":
    unittest.main()
