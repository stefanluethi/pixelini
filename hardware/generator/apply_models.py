"""Sets the project's own 3D models on a loaded board: apply(board). Safe to call repeatedly."""
import os
import subprocess
import pcbnew as p

HW = os.path.join(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip(), 'hardware')
OX, OY = 100, 50                      # board origin in KiCad coordinates
DISPLAY = 'Display_LS013B7DH03'
OWN = {                               # footprint name -> model names
    'RFECA3216': ['RFECA3216060A1T'],
    'FH34SRJ-10S_LS013B7DH03': ['FH34SRJ-10S-0.5SH'],
    'BatteryHolder_MPD_BC2003_1x2032': ['BatteryClip_MPD_BC-2003', 'Battery_CR2032'],
    'QFN-32-1EP_4x4mm_P0.4mm_EP2.65x2.65mm_ThermalVias': ['QFN-32-1EP_4x4mm_P0.4mm_EP2.65x2.65mm'],
    DISPLAY: ['LS013B7DH03_display', 'LS013B7DH03_cable'],
}
NO_BODY = {'Pads_1x07'}               # bare pads, and H1, which has no library name


def names(fp):
    n = str(fp.GetFPID().GetLibItemName())
    if n in NO_BODY or not n:
        return []
    return OWN.get(n, [n])


def apply(board, hw=HW, verbose=False):
    if not any(str(f.GetFPID().GetLibItemName()) == DISPLAY for f in board.GetFootprints()):
        f = p.FootprintLoad(hw + '/pixelini.pretty', DISPLAY)
        f.SetFPID(p.LIB_ID('pixelini', DISPLAY))
        f.SetReference('DS1')
        f.SetPosition(p.VECTOR2I(p.FromMM(OX + 13.5), p.FromMM(OY + 15.2)))
        board.Add(f)
    missing = []
    for f in board.GetFootprints():
        f.Models().clear()
        for n in names(f):
            if not os.path.exists(f'{hw}/models/{n}.step'):
                missing.append(f'{f.GetReference()}: {n}')
                continue
            m = p.FP_3DMODEL()
            m.m_Filename = '${KIPRJMOD}/models/' + n + '.step'
            m.m_Scale = p.VECTOR3D(1, 1, 1)
            m.m_Rotation = p.VECTOR3D(0, 0, 0)
            m.m_Offset = p.VECTOR3D(0, 0, 0)
            m.m_Show = True
            f.Add3DModel(m)
        if verbose:
            print(f.GetReference(), [m.m_Filename for m in f.Models()], 'DNP' if f.IsDNP() else '')
    if missing:
        raise RuntimeError('3D models missing: ' + ', '.join(missing))
    return board


if __name__ == '__main__':            # apply_models.py in.kicad_pcb [out.kicad_pcb]
    import sys
    b = p.LoadBoard(sys.argv[1])
    apply(b, verbose=True)
    p.SaveBoard(sys.argv[-1], b)
