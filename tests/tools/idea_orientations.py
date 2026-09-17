"""Reference geometry from the IDEA simulator runs of docs/simulator-test-plan.md (S2, S3, S4).

Values read from the simulator output of each run (kept outside the repository):
`sNormal`, `sPosition` and `dInPlaneRot` of `sSliceArray.asSlice[0]` in `SimulationProtocol.pro`
(a missing value is 0), the rotation matrix of the event blocks in `SimulationProtocol_INF.dsv`
(rows eP, eR, eS, in scanner coordinates), and the P/R/S shift of the frequency/phase events,
divided by 18286.07 units per mm. The `.pro` file rounds the normal to 6 digits.
"""

# name: (normal (dSag, dCor, dTra), dInPlaneRot (rad), matrix rows eP, eR, eS)
ORIENTATIONS = {
    # transverse
    "S.1.3": (
        (0.0, 0.0, 1.0),
        0.0,
        (
            (1.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
            (0.0, 0.0, 1.0),
        ),
    ),
    # sagittal
    "S.2.sag-iso-5mm": (
        (1.0, 0.0, 0.0),
        0.0,
        (
            (0.0, 0.0, 1.0),
            (0.0, 1.0, 0.0),
            (-1.0, 0.0, 0.0),
        ),
    ),
    # coronal
    "S.3.cor-iso-5mm": (
        (0.0, 1.0, 0.0),
        0.0,
        (
            (0.0, 0.0, -1.0),
            (-1.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
        ),
    ),
    # T>C 20
    "S.3.t>c20-iso-5mm": (
        (0.0, -0.34202, 0.939693),
        0.0,
        (
            (1.0, 0.0, 0.0),
            (0.0, 0.9396927112094517, 0.342019894888923),
            (0.0, -0.342019894888923, 0.9396927112094517),
        ),
    ),
    # T>C 20 >S 15
    "S.3.t>c20>s15-iso-5mm": (
        (-0.258819, -0.330366, 0.907673),
        0.0,
        (
            (0.9659258121475316, 0.08852135573020209, -0.24321039247289283),
            (0.0, 0.9396926056290258, 0.34202018496885855),
            (0.2588190978794485, -0.33036612493689366, 0.9076733432612468),
        ),
    ),
    # transverse, in-plane 30
    "S.3.ax-inplane30-iso-5mm": (
        (0.0, 0.0, 1.0),
        0.523598775598,
        (
            (0.866025403784588, 0.4999999999997412, 0.0),
            (-0.4999999999997412, 0.866025403784588, 0.0),
            (0.0, 0.0, 1.0),
        ),
    ),
    # transverse, phase encode R>>L (in-plane 90)
    "S.3.ax-inplane90-iso-5mm": (
        (0.0, 0.0, 1.0),
        1.57079632679,
        (
            (4.8965888601467475e-12, 1.0, 0.0),
            (-1.0, 4.8965888601467475e-12, 0.0),
            (0.0, 0.0, 1.0),
        ),
    ),
    # transverse, in-plane 180
    "S.3.ax-inplane180-iso-5mm": (
        (0.0, 0.0, 1.0),
        3.14159265359,
        (
            (-1.0, -2.0682310711021444e-13, 0.0),
            (2.0682310711021444e-13, -1.0, 0.0),
            (0.0, 0.0, 1.0),
        ),
    ),
    # T>C 20 >S 15, in-plane 30 (S4 case 1)
    "S.4.1-5mm": (
        (-0.258819, -0.330366, 0.907673),
        0.523598775598,
        (
            (0.8365162914910221, 0.5465080456540772, -0.03961628586160437),
            (-0.48296290607351583, 0.7695369903581906, 0.4178033650265187),
            (0.2588190978794485, -0.33036612493689366, 0.9076733432612468),
        ),
    ),
}

# name: (normal (dSag, dCor, dTra), dInPlaneRot (rad), position (dSag, dCor, dTra) in mm,
#        P/R/S shift in mm)
SHIFTS = {
    # S2 case 1
    "S.2.1-5mm": ((0.0, 0.0, 1.0), 0.0, (0.0, 10.0, 0.0), (0.0, -10.0, 0.0)),
    # S2 case 2
    "S.2.sag-10mm_slice-5mm": ((1.0, 0.0, 0.0), 0.0, (10.0, 0.0, 0.0), (0.0, 0.0, -10.0)),
    # S2 case 3
    "S.2.ax-neg20mm_ro-5mm": ((0.0, 0.0, 1.0), 0.0, (20.0, 0.0, 0.0), (20.000001, 0.0, 0.0)),
    # S2 case 3, extra run
    "S.2.ax-10mm_ro-5mm": ((0.0, 0.0, 1.0), 0.0, (-10.0, 0.0, 0.0), (-10.0, 0.0, 0.0)),
    # S2 case 4a
    "S.2.ax-13mm_ph-neg7mm_ro-5mm": ((0.0, 0.0, 1.0), 0.0, (7.0, 13.0, 0.0), (7.0, -13.0, 0.0)),
    # S2 case 4b
    "S.2.sag-11mm_slice-7mm_ph-5mm": ((1.0, 0.0, 0.0), 0.0, (11.0, 7.0, 0.0), (0.0, -7.0, -11.0)),
    # S4 case 1
    "S.4.1-5mm": (
        (-0.258819, -0.330366, 0.907673),
        0.523598775598,
        (13.0, 7.0, 0.0),
        (7.049154, -11.665275, 5.677209),
    ),
    # S4 case 2
    "S.4.2-5mm": ((0.0, 0.0, 1.0), 1.57079632679, (10.0, 0.0, 0.0), (0.0, -10.0, 0.0)),
}
