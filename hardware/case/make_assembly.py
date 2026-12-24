"""Joins the board's 3D model (with display, cable and cell) and the case into assembly.step.

Run in this folder:  uv run --no-project --with cadquery python make_assembly.py
Needs kicad-cli. The parts keep their names, so the lid or shell can be hidden in the viewer.
"""
import subprocess
import tempfile

from OCP.IFSelect import IFSelect_ReturnStatus
from OCP.Quantity import Quantity_Color, Quantity_TypeOfColor
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool

from make_case import lid, shell

document = TDocStd_Document(TCollection_ExtendedString("weartube"))
with tempfile.TemporaryDirectory() as folder:
    board = folder + "/board.step"
    subprocess.run(["kicad-cli", "pcb", "export", "step", "--subst-models", "--user-origin", "100x50mm",
                    "--no-dnp", "-f", "-o", board, "../weartube.kicad_pcb"], check=True, stdout=subprocess.DEVNULL)
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetColorMode(True)
    assert reader.ReadFile(board) == IFSelect_ReturnStatus.IFSelect_RetDone
    reader.Transfer(document)

shapes = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())
colors = XCAFDoc_DocumentTool.ColorTool_s(document.Main())
for name, part, rgb in (("case-shell", shell(), (0.95, 0.45, 0.25)), ("case-lid", lid(), (0.3, 0.55, 0.75))):
    label = shapes.AddShape(part.val().wrapped, False)
    TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
    colors.SetColor(label, Quantity_Color(*rgb, Quantity_TypeOfColor.Quantity_TOC_sRGB), XCAFDoc_ColorType.XCAFDoc_ColorGen)

writer = STEPCAFControl_Writer()
writer.SetNameMode(True)
writer.SetColorMode(True)
writer.Transfer(document)
assert writer.Write("assembly.step") == IFSelect_ReturnStatus.IFSelect_RetDone
