# PyInstaller build file: python -m PyInstaller greek_analysis_tool.spec
# Produces dist/Greek Analysis Tool.exe (one file, no console window) with the database bundled.

a = Analysis(
    ["greek_analysis_tool.py"],
    pathex=[".."],      # the project folder: bible_core, verse_referencer, toolkit
    datas=[("data/nt.sqlite", "data"), ("NOTICE.txt", ".")],
    excludes=["numpy", "pandas", "matplotlib"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="Greek Analysis Tool",
    console=False,
    upx=False,
)
