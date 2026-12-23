"""Exercise the operating system lock in two independent Python processes."""
import multiprocessing
import tempfile
import unittest
from pathlib import Path

from voice_archive import archive


def hold_lock(root, channel):
    with archive.writer_lock(archive.open_archive(root)):
        channel.send("locked")
        channel.recv()  # deliberately interrupted by the parent


class WriterLockTests(unittest.TestCase):
    def test_second_writer_refused_until_holder_is_terminated(self):
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "Ääni Praha červen"
            store, _ = archive.init_archive(root)
            parent, child = context.Pipe()
            with parent, child:
                holder = context.Process(target=hold_lock, args=(root, child))
                holder.start()
                try:
                    child.close()
                    self.assertTrue(parent.poll(15), "writer did not acquire the lock")
                    self.assertEqual(parent.recv(), "locked")
                    with self.assertRaisesRegex(archive.ArchiveError, "write lock"):
                        with archive.writer_lock(store):
                            self.fail("concurrent writer acquired the lock")
                finally:
                    holder.terminate()
                    holder.join(10)
                    if holder.is_alive():
                        holder.kill()
                        holder.join(5)
                    self.assertFalse(holder.is_alive())
                    holder.close()
            self.assertTrue((root / archive.LOCK).is_file())
            with archive.writer_lock(store):
                self.assertEqual(archive.open_archive(root).root, root.resolve())
