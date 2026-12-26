# ADR 0006 — Exact committed files in disposable workspaces

Accepted for Day 10.

A task identifies requested work. A separate operator policy determines which
local sources the factory may read. Start with an empty immutable Policy.
Only trusted application wiring may supply canonical absolute roots and
Grant tuples. Each grant pins one exact owner/name to one local repository,
one lowercase 40-hex commit and a tuple of literal file paths. Reject aliases,
duplicate identities and conflicting sources. The operator verifies the source
association independently. A remote URL, an existing object, an approval or a
model response cannot establish trust. No checkout endpoint is exposed.

Use a private temporary Git directory with synthetic HEAD and empty refs.
Only GIT_OBJECT_DIRECTORY points to the trusted source object store. The
adapter runs /usr/bin/git cat-file --batch with fixed arguments, an explicit
environment, no shell, no external protocols, no lazy fetch, no inherited
config and no checkout. Read raw objects by ID, checking header, length,
object hash and type. Walk exact tree entries from the commit. Require
directory mode 40000 and final mode 100644. Reject alternates, worktree
indirection, symlinks, submodules, executable blobs and unsupported modes.
The Git object ID verifies object identity. It does not authenticate authors.

Materialize only approved bytes in a separate private root. Keep the manifest
outside the file tree, in trusted memory. Traverse directories relative to
open descriptors. Use no-follow, exclusive creation, private permissions,
single-link regular file checks, inode checks and SHA-256 on reads. Cleanup
uses fd-relative symlink-resistant removal and refuses a replaced directory.
A collision never transfers ownership. A crash or suspicious replacement can
leave files requiring operator inspection.

Trust the OS, Git binary, local storage, object store layout, private temp
area, parents of configured roots and the factory process. Source config
and committed text are untrusted. No hostile same-user process may mutate
those roots or Git storage concurrently. Path checks and cleanup still have
rename races. A same-user process could read files outside this API. Content
screening cannot identify every possible credential. Operators must approve
only non-sensitive source. Resource caps bound copied data and Git output,
not all internal decompression, CPU or memory use. Day 11 must isolate any
execution independently. Never give an agent the source path or host access.
