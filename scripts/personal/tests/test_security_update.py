import importlib.util
from pathlib import Path
import unittest


def load_module():
    path = Path(__file__).resolve().parents[1] / "security-update.py"
    spec = importlib.util.spec_from_file_location("security_update", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SU = load_module()


class SecurityUpdateTests(unittest.TestCase):
    def test_select_latest_stable_tag_ignores_nightlies_and_sorts_numerically(self):
        tags = [
            "v0.2.9",
            "v0.2.49",
            "v0.2.50",
            "v0.2.51-nightly.3",
            "engine-d3692209aec4",
            "windows-engine-20261128-1",
        ]
        self.assertEqual(SU.select_latest_stable_tag(tags), "v0.2.50")

    def test_pbxproj_diff_accepts_version_only_changes(self):
        diff = "\n".join([
            "--- a/apps/browser/macos/Ardia.xcodeproj/project.pbxproj",
            "+++ b/apps/browser/macos/Ardia.xcodeproj/project.pbxproj",
            "@@ -392,7 +392,7 @@",
            "-\t\t\t\tCURRENT_PROJECT_VERSION = 141;",
            "+\t\t\t\tCURRENT_PROJECT_VERSION = 147;",
            "-\t\t\t\tMARKETING_VERSION = 0.2.49;",
            "+\t\t\t\tMARKETING_VERSION = 0.2.50;",
        ])
        self.assertTrue(SU.pbxproj_diff_is_version_only(diff))

    def test_pbxproj_diff_rejects_non_version_changes(self):
        diff = "\n".join([
            "--- a/apps/browser/macos/Ardia.xcodeproj/project.pbxproj",
            "+++ b/apps/browser/macos/Ardia.xcodeproj/project.pbxproj",
            "-\t\t\t\tMARKETING_VERSION = 0.2.49;",
            "+\t\t\t\tMARKETING_VERSION = 0.2.50;",
            "+\t\t\t\tDEVELOPMENT_TEAM = OTHER;",
        ])
        self.assertFalse(SU.pbxproj_diff_is_version_only(diff))

    def test_evaluate_scope_allows_pure_engine_security_release(self):
        files = [
            ".github/workflows/engine-ci.yml",
            "apps/browser/macos/Ardia.xcodeproj/project.pbxproj",
            "docs/release-notes/0.2.50.md",
            "engine/patches/series",
            "packages/ardiacore/prebuilt-engines.tsv",
            "packages/ardiacore/scripts/ubo.sh",
            "scripts/engine/ci/plan.py",
        ]
        pbx_diff = "-MARKETING_VERSION = 0.2.49;\n+MARKETING_VERSION = 0.2.50;\n"
        result = SU.evaluate_scope(files, pbx_diff)
        self.assertTrue(result["ok"])
        self.assertEqual(result["out_of_scope_files"], [])
        self.assertEqual(result["gpui_files"], [])
        self.assertEqual(result["changed_workflows"], [".github/workflows/engine-ci.yml"])

    def test_evaluate_scope_blocks_ui_and_gpui_changes(self):
        files = [
            "engine/patches/series",
            "apps/browser/src/state/tabs.ts",
            "crates/ardia-ui/src/lib.rs",
            "Cargo.toml",
        ]
        result = SU.evaluate_scope(files)
        self.assertFalse(result["ok"])
        self.assertEqual(
            result["out_of_scope_files"],
            ["Cargo.toml", "apps/browser/src/state/tabs.ts", "crates/ardia-ui/src/lib.rs"],
        )
        self.assertEqual(result["gpui_files"], ["Cargo.toml", "crates/ardia-ui/src/lib.rs"])

    def test_parse_chromium_version(self):
        ini = "[chromium]\nversion = 158.0.8127.107\ncommit = abc\n"
        self.assertEqual(SU.parse_chromium_version(ini), "158.0.8127.107")

    def test_find_prebuilt_engine_row(self):
        tsv = "aaa\tengine-aaa\tsha1\nd3692209aec4533d73b4f55307bbfe8adedfda5b\tengine-d3692209aec4\tsha2\n"
        self.assertEqual(
            SU.find_prebuilt_engine_row(tsv, "d3692209aec4533d73b4f55307bbfe8adedfda5b"),
            ("engine-d3692209aec4", "sha2"),
        )
        self.assertIsNone(SU.find_prebuilt_engine_row(tsv, "missing"))

    def test_parse_merge_tree_conflicts(self):
        sample = "deadbeef\napps/browser/src/foo.ts\npackages/a/bar.ts\n\nAuto-merging apps/browser/src/foo.ts\n"
        self.assertEqual(
            SU.parse_merge_tree_conflicts(sample),
            ["apps/browser/src/foo.ts", "packages/a/bar.ts"],
        )
        self.assertEqual(SU.parse_merge_tree_conflicts("deadbeef\n"), [])


if __name__ == "__main__":
    unittest.main()
