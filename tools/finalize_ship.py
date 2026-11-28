# -*- coding: utf-8 -*-
"""以前这个脚本会裁掉立绘底部（为了去掉 CogView 水印）再重建预览。

现在的立绘没有那块水印，再裁会把构图裁歪。
换图之后直接跑 inline_preview_images.py。本文件保留成转发，避免旧命令裁坏图。
"""
import os
import runpy
import sys

here = os.path.dirname(os.path.abspath(__file__))
target = os.path.join(here, "inline_preview_images.py")
print("finalize_ship.py 不再裁图，改为刷新 preview.html")
sys.argv = [target]
runpy.run_path(target, run_name="__main__")
