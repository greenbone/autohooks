# SPDX-FileCopyrightText: 2019-2024 Greenbone AG
#
# SPDX-License-Identifier: GPL-3.0-or-later
#

import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from autohooks.utils import (
    GitError,
    exec_git,
    get_git_directory_path,
    get_git_hook_directory_path,
    get_project_autohooks_plugins_path,
    get_project_root_path,
    get_pyproject_toml_path,
    is_project_root,
    is_split_env,
)
from tests import tempdir


class ExecGitTestCase(unittest.TestCase):
    def test_exec_fail(self):
        with (
            tempdir(change_into=True),
            self.assertRaisesRegex(
                GitError,
                r"Git command '\['git', 'foo'\]' returned non-zero exit "
                "status 1",
            ) as err,
        ):
            exec_git("foo")

        exception = err.exception
        self.assertEqual(exception.cmd, ["git", "foo"])
        self.assertEqual(exception.returncode, 1)

    def test_exec_ignore_error(self):
        with tempdir(change_into=True):
            self.assertEqual(exec_git("foo", ignore_errors=True), "")

    def test_exec_success(self):
        with tempdir(change_into=True):
            exec_git("init")


class GitHookDirPathTestCase(unittest.TestCase):
    def test_get_git_hook_directory_path(self):
        path = Path("foo")
        git_hook_dir_path = get_git_hook_directory_path(path)
        self.assertEqual(git_hook_dir_path, path / "hooks")

    def test_with_env_pwd(self):
        with TemporaryDirectory() as f:
            temp_path = Path(f)

            exec_git("-C", str(temp_path), "init")

            os.chdir(str(temp_path))

            git_dir_path = (temp_path / ".git").resolve()

            git_hook_dir_path = get_git_hook_directory_path()
            self.assertEqual(git_hook_dir_path, git_dir_path / "hooks")

    def test_in_linked_worktree(self):
        # git runs hooks from the common git dir, not from the worktree's
        # own .git/worktrees/<name> dir
        with tempdir() as temp_path:
            main_path = temp_path / "main"
            worktree_path = temp_path / "worktree"
            exec_git("init", str(main_path))
            exec_git(
                "-C",
                str(main_path),
                "-c",
                "user.name=autohooks",
                "-c",
                "user.email=autohooks@example.com",
                "commit",
                "--allow-empty",
                "-m",
                "init",
            )
            exec_git(
                "-C", str(main_path), "worktree", "add", str(worktree_path)
            )
            (worktree_path / "foo").mkdir()

            for cwd in (worktree_path, worktree_path / "foo"):
                with self.subTest(cwd=cwd):
                    os.chdir(str(cwd))

                    self.assertEqual(
                        get_git_hook_directory_path(),
                        (main_path / ".git" / "hooks").resolve(),
                    )


class IsProjectRootTestCase(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.temp_path = Path(self.tempdir.name)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_no_root(self):
        self.assertFalse(is_project_root(self.temp_path))

    def test_pyproject_toml(self):
        pyproject_toml = self.temp_path / "pyproject.toml"
        pyproject_toml.touch()

        self.assertTrue(pyproject_toml.exists())
        self.assertTrue(is_project_root(self.temp_path))

    def test_dot_git(self):
        git_dir = self.temp_path / ".git"
        git_dir.mkdir()

        self.assertTrue(git_dir.exists())
        self.assertTrue(git_dir.is_dir())
        self.assertTrue(is_project_root(self.temp_path))

    def test_setup_py(self):
        setup_py = self.temp_path / "setup.py"
        setup_py.touch()

        self.assertTrue(setup_py.exists())
        self.assertTrue(is_project_root(self.temp_path))

    def test_setup_cfg(self):
        setup_cfg = self.temp_path / "setup.cfg"
        setup_cfg.touch()

        self.assertTrue(setup_cfg.exists())
        self.assertTrue(is_project_root(self.temp_path))


class GetProjectRootPath(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.temp_path = Path(self.tempdir.name).resolve()

    def tearDown(self):
        self.tempdir.cleanup()

    def test_direct_root(self):
        setup_py = self.temp_path / "setup.py"
        setup_py.touch()

        root_path = get_project_root_path(self.temp_path)

        self.assertEqual(root_path, self.temp_path)

    def test_with_sub_directory(self):
        sub_path = self.temp_path / "foo"
        sub_path.mkdir()
        setup_py = self.temp_path / "setup.py"
        setup_py.touch()

        root_path = get_project_root_path(sub_path)

        self.assertEqual(root_path, self.temp_path)

    def test_without_project_root(self):
        root_path = get_project_root_path(self.temp_path)

        self.assertEqual(root_path, self.temp_path)

    def test_with_env_pwd(self):
        setup_py = self.temp_path / "setup.py"
        setup_py.touch()
        sub_path = self.temp_path / "foo"
        sub_path.mkdir()

        os.chdir(str(self.temp_path))

        root_path = get_project_root_path()

        self.assertEqual(root_path, self.temp_path)


class GetProjectAutohooksPluginsPathTestCase(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.temp_path = Path(self.tempdir.name).resolve()

        setup_py = self.temp_path / "setup.py"
        setup_py.touch()

    def tearDown(self):
        self.tempdir.cleanup()

    def test_with_subpath(self):
        sub_path = self.temp_path / "foo"
        sub_path.mkdir()

        autohooks_plugins_path = get_project_autohooks_plugins_path(sub_path)
        self.assertEqual(autohooks_plugins_path, self.temp_path / ".autohooks")

    def test_with_env_pwd(self):
        os.chdir(str(self.temp_path))

        autohooks_plugins_path = get_project_autohooks_plugins_path()
        self.assertEqual(autohooks_plugins_path, self.temp_path / ".autohooks")


class GetPyProjectTomlPathTestCase(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.temp_path = Path(self.tempdir.name).resolve()

    def tearDown(self):
        self.tempdir.cleanup()

    def test_with_pyproject_toml_file(self):
        pyproject_toml_file = self.temp_path / "pyproject.toml"
        pyproject_toml_file.touch()

        sub_path = self.temp_path / "foo"
        sub_path.mkdir()

        pyproject_toml_path = get_pyproject_toml_path(sub_path)
        self.assertEqual(pyproject_toml_path, self.temp_path / "pyproject.toml")

    def test_with_env_pwd(self):
        os.chdir(str(self.temp_path))

        setup_py = self.temp_path / "setup.py"
        setup_py.touch()

        pyproject_toml_path = get_pyproject_toml_path()
        self.assertEqual(pyproject_toml_path, self.temp_path / "pyproject.toml")


class GetGitDirectoryPath(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.temp_path = Path(self.tempdir.name).resolve()

        exec_git("-C", str(self.temp_path), "init")

        self.git_dir_path = (self.temp_path / ".git").resolve()

        self.assertTrue(self.git_dir_path.exists())

    def tearDown(self):
        self.tempdir.cleanup()

    def test_with_root_dir(self):
        os.chdir(str(self.temp_path))

        git_dir_path = get_git_directory_path()
        self.assertEqual(git_dir_path, self.git_dir_path.resolve())

    def test_with_subdir(self):
        sub_path = self.temp_path / "foo"
        sub_path.mkdir()

        os.chdir(str(self.temp_path))

        git_dir_path = get_git_directory_path()
        self.assertEqual(git_dir_path, self.git_dir_path)

    def test_no_git_directory(self):
        with tempdir(change_into=True), self.assertRaises(GitError):
            get_git_directory_path()


class IsSplitEnvTestCase(unittest.TestCase):
    @patch("subprocess.run")
    def test_is_split_env(self, subprocess_mock: MagicMock):
        self.assertTrue(is_split_env())

        subprocess_mock.assert_called_once_with(
            ["/usr/bin/env", "-S", "echo", "True"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=True,
        )

    @patch("subprocess.run")
    def test_is_not_split_env(self, subprocess_mock: MagicMock):
        subprocess_mock.side_effect = subprocess.CalledProcessError(1, ["foo"])
        self.assertFalse(is_split_env())

        subprocess_mock.assert_called_once_with(
            ["/usr/bin/env", "-S", "echo", "True"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=True,
        )


if __name__ == "__main__":
    unittest.main()
