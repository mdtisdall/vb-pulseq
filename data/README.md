# Gradient system files

Put the Siemens gradient system `.asc` files of the scanner in this directory.
The PNS prediction (`seq-report --gradient-asc PATH`) needs them. Without them,
the prediction uses pypulseq's example hardware, which is not a real scanner.

The files are Siemens-confidential. `.gitignore` ignores `data/*.asc`, so git
does not commit them. Do not force-add them, and do not rename them to an
extension other than `.asc`.

## Files

A gradient system has two files. Put both of them here:

- `MP_GradSys_<GPA>_<engine>_<coil>.asc`, for example
  `MP_GradSys_K2309_2250V_951A_XR_AS82.asc` (MAGNETOM Prisma, AS82 coil). It
  has the gradient limits and the acoustic resonances. pypulseq and the
  safe_pns_prediction README give names of the form `MP_GPA_<GPA>_<coil>.asc`,
  which other software versions may use.
- `MP_GradSys_<GPA>_<engine>_<coil>_GSWD_SAFETY.asc`. It has the SAFE PNS
  model parameters (`GradPatSup.Phys.PNS.flGSWD*`). The first file includes it
  with a `$INCLUDE` line.

pypulseq's `.asc` reader does not follow `$INCLUDE`. It also ignores the lines
after the first `### ASCCONV END ###`. Until `--gradient-asc` reads the include,
give it one file that has the contents of the `_GSWD_SAFETY.asc` file in place
of the `$INCLUDE` line, without that file's `### ASCCONV` lines. Keep that
file in this directory too.

## Where to get the files

`docs/scanner-test-plan.md` (Scanner setup) tells where the files are on the
scanner host. The IDEA installation can also have them. The IDEA files can
replace the scanner files if the gradient system and the software version are
the same.
Record the source of the files, the software version, and the `imprint` output
of the scanner.

## Worktrees

A new worktree in `.worktrees/` does not get these files. Give the path to the
files in the main checkout, for example
`--gradient-asc ../../data/<file>.asc`.
