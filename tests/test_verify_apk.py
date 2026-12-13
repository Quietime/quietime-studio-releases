import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import verify_apk as release


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"ANDROID_HOME": str(self.root / "sdk")}))
        self.tag = "v1.2.3"
        self.metadata = ("package: name='com.quietime.studio' versionCode='10203' versionName='1.2.3' "
                         "platformBuildVersionName='16'\nsdkVersion:'34'\ntargetSdkVersion:'36'\n")
        self.signer = f"Signer #1 certificate SHA-256 digest: {release.SIGNER}\n"
        self.tools = self.enterContext(patch("subprocess.check_output", side_effect=self.tool))
        self.stage(self.tag)

    def tool(self, command, **_):
        return self.metadata if command[0].name == "aapt" else self.signer

    def stage(self, tag, data=b"test APK bytes"):
        self.apk = self.root / f"QuietimeStudio-{tag}.apk"
        self.sha = self.apk.with_suffix(".apk.sha256")
        self.apk.write_bytes(data)
        self.sha.write_text(f"{hashlib.sha256(data).hexdigest()}  {self.apk.name}\n", encoding="ascii")

    def test_valid_package_is_checked_with_both_tools(self):
        release.verify(self.tag, self.root)
        self.assertEqual([c.args[0][0].name for c in self.tools.call_args_list], ["aapt", "apksigner"])

    def test_ambiguous_or_uninstallable_versions_stop_before_looking_for_files(self):
        for tag in ["v01.2.3", "v1.02.3", "v1.2.03", "v0.0.0", "v210000.0.1",
                    "v1.100.0", "v1.2.3-rc", "v1.2.3\n", "../v1.2.3"]:
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, "version|tag|MAJOR"):
                release.verify(tag, self.root)
        self.tools.assert_not_called()

    def test_extra_packages_and_orphaned_digests_block_upload(self):
        for filename in ["old.apk", "stale.apk.sha256", "second.APK"]:
            extra = self.root / filename
            extra.write_bytes(b"other")
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                release.verify(self.tag, self.root)
            extra.unlink()
        self.tools.assert_not_called()

    def test_empty_files_and_tampered_content_fail_before_running_tools(self):
        self.stage(self.tag, b"")
        with self.assertRaises(ValueError):
            release.verify(self.tag, self.root)
        self.stage(self.tag)
        self.apk.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            release.verify(self.tag, self.root)
        self.tools.assert_not_called()

    def test_wrong_filename_even_with_correct_digest_is_rejected(self):
        self.sha.write_text(self.sha.read_text().replace(self.apk.name, "other.apk"))
        with self.assertRaises(ValueError):
            release.verify(self.tag, self.root)
        self.tools.assert_not_called()

    def test_symbolic_links_are_rejected_for_both_files(self):
        for file in [self.apk, self.sha]:
            target = file.with_suffix(".linked")
            file.rename(target)
            file.symlink_to(target)
            with self.subTest(file=file.name), self.assertRaises(ValueError):
                release.verify(self.tag, self.root)
            file.unlink()
            target.rename(file)
        self.tools.assert_not_called()

    def test_mismatched_identity_and_debug_builds_cannot_publish(self):
        original = self.metadata
        for value in [original.replace("studio", "other"), original.replace("10203", "10202"),
                      original.replace("1.2.3", "1.2.4"), original + "application-debuggable\n"]:
            with self.subTest(info=value), self.assertRaises(ValueError):
                self.metadata = value
                release.verify(self.tag, self.root)

    def test_unknown_or_extra_signer_is_rejected(self):
        for report in ["", self.signer.replace(release.SIGNER, "0" * 64),
                       self.signer + self.signer.replace("#1", "#2"), "untrusted " + self.signer]:
            with self.subTest(report=report), self.assertRaises(ValueError):
                self.signer = report
                release.verify(self.tag, self.root)

    def release_data(self):
        return {"tag_name": self.tag, "draft": False, "assets": [
            {"name": file.name, "size": file.stat().st_size, "state": "uploaded",
             "digest": "sha256:" + hashlib.sha256(file.read_bytes()).hexdigest()}
            for file in [self.sha, self.apk]
        ]}

    def test_uploaded_files_match_independently_of_order(self):
        release.verify_published(self.tag, self.root, self.release_data())
        self.tools.assert_not_called()

    def test_incomplete_or_different_release_blocks_cleanup(self):
        for change in [{"tag_name": "v1.2.4"}, {"draft": True}, {"assets": []}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                release.verify_published(self.tag, self.root, {**self.release_data(), **change})
        for index in (0, 1):
            for change in [{"size": 0}, {"digest": None}, {"state": "new"}, {"name": "other.apk"}]:
                data = self.release_data()
                data["assets"][index].update(change)
                with self.subTest(index=index, change=change), self.assertRaises(ValueError):
                    release.verify_published(self.tag, self.root, data)
