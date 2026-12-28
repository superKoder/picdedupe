import unittest
from unittest.mock import Mock

from picdeduper import common as pdc
from picdeduper import evaluation as pde
from picdeduper.indexstore import IndexStore
from picdeduper.picdeduper import PicDeduper
from picdeduper.platform import FakePlatform


class EvaluationTests(unittest.TestCase):

    def setUp(self):
        self.platform = FakePlatform()
        self.store = IndexStore(self.platform)
        self.photo = {
            pdc.KEY_FILE_HASH: "original",
            pdc.KEY_FILE_CORE_NAME: "IMG_0001",
            pdc.KEY_IMAGE_RES: "3024x4032",
            pdc.KEY_IMAGE_DATE: "2022-11-16 22:55:32 -0700",
            pdc.KEY_FILE_DATE: "2022-11-16 22:55:32 -0700",
            pdc.KEY_IMAGE_CREATOR: "",
            pdc.KEY_IMAGE_LOC: None,
            pdc.KEY_IMAGE_ANGLES: "",
        }
        self.store.data.add("old.jpg", self.photo)

    def test_date_and_resolution_alone_are_inconclusive(self):
        candidate = dict(self.photo, file_hash="other")
        result = pde.evaluate("new.jpg", candidate, self.store)
        self.assertFalse(result.has_image_property_dupes())
        self.assertFalse(result.is_completely_unique())

    def test_matching_camera_and_timestamp_still_match(self):
        self.photo[pdc.KEY_IMAGE_CREATOR] = "Camera A"
        candidate = dict(self.photo, file_hash="other")
        result = pde.evaluate("new.jpg", candidate, self.store)
        self.assertEqual(result.paths_with_same_image_properties(), {"old.jpg"})

    def test_sparse_metadata_does_not_hide_a_hash_match(self):
        candidate = dict(self.photo, image_date=None)
        result = pde.evaluate("new.jpg", candidate, self.store)
        self.assertEqual(result.paths_with_same_hash(), {"old.jpg"})
        self.assertFalse(result.has_incorrect_file_time())

    def test_candidate_is_not_its_own_duplicate(self):
        self.photo[pdc.KEY_IMAGE_CREATOR] = "Camera A"
        result = pde.evaluate("old.jpg", self.photo, self.store)
        self.assertTrue(result.is_completely_unique())

    def test_conflicting_second_hash_cannot_trigger_an_action(self):
        path = "in/IMG_0001.jpg"
        self.platform.configure_every_file_path("in", [path])
        fingerprinter, processor = Mock(), Mock()
        fingerprinter.image_signature_dict_of.side_effect = lambda _, props: props.update(self.photo)
        fingerprinter.double_check_dupes.return_value = False
        PicDeduper(self.platform, fingerprinter, processor).evaluate_candidate_dir(self.store, "in")
        checked = fingerprinter.double_check_dupes.call_args[0][0]
        self.assertEqual(set(checked), {"old.jpg", path})
        processor.process.assert_not_called()

    def test_sparse_photo_gets_a_note_without_changing_files(self):
        path = "in/IMG_0001.jpg"
        note = path + ".txt"
        self.platform.configure_every_file_path("in", [path])
        self.platform.configure_path_exists(note, False)
        fingerprinter, processor = Mock(), Mock()
        candidate = dict(self.photo, file_hash="other", image_date=None)
        fingerprinter.image_signature_dict_of.side_effect = lambda _, props: props.update(candidate)
        deduper = PicDeduper(self.platform, fingerprinter, processor)
        deduper.evaluate_candidate_dir(self.store, "in")
        self.assertIn("metadata", self.platform.read_text_file(note))
        self.platform.write_text_file(note, "User note")
        deduper.evaluate_candidate_dir(self.store, "in")
        self.assertEqual(self.platform.read_text_file(note), "User note")
        processor.process.assert_not_called()

    def test_is_consistent_time(self):
        self.assertTrue(pde.is_consistent_time({
            pdc.KEY_IMAGE_DATE: "2022-11-16 22:55:32 -0700",
            pdc.KEY_FILE_DATE: "2022-11-16 22:55:32 -0700",
        }))
        self.assertTrue(pde.is_consistent_time({
            pdc.KEY_IMAGE_DATE: "2022-11-16 22:55:32 -0700",
            pdc.KEY_FILE_DATE: "2022-11-17 07:55:32 +0200",
        }))
        self.assertFalse(pde.is_consistent_time({
            pdc.KEY_IMAGE_DATE: "2022-11-16 22:55:32 -0300",
            pdc.KEY_FILE_DATE: "2022-11-16 22:55:32 +0300",
        }))
