# export_onnx.py — Xuat yolov8n.pt sang ONNX (v6, chi xuat + do).
#
# Chay:  python export_onnx.py [--model yolov8n.pt] [--out yolov8n.onnx]
#        python export_onnx.py --check yolov8n.onnx
#
# Xuat xong KHONG tu doi app sang ONNX: app.py / main.py van dung
# PyTorch nhu cu (NEXT_LOOP.md §2.5: ONNX la GO, nhung phai do tren
# may that truoc — dung bench.py de do — roi moi chuyen). File ONNX
# chi de do + de sau nay cam vao detector truong.
#
# LUU Y GIAY PHEP (NEXT_LOOP.md §2.3): xuat sang ONNX KHONG doi
# giay phep. YOLO Ultralytics la AGPL-3.0 — code, model, kien truc,
# pipeline huan luyen VA model da train deu AGPL. Muon ban app dong
# thi hoac mo toan bo source theo AGPL, hoac mua Enterprise License,
# hoac thay detector bang model Apache-2.0/MIT (EfficientDet-Lite0).
# Khong phai tu van phap ly — hoi luat su truoc khi ban chinh thuc.
import argparse
import json
import os
import sys
import time


def export_model(model_path="yolov8n.pt", out_path="yolov8n.onnx",
                 imgsz=640):
    """Xuat model sang ONNX qua ultralytics. Tra dict ket qua.
    Thieu ultralytics/model thi tra status 'skipped' + huong dan,
    KHONG raise (de bench/CI chay duoc ca khi thieu thu vien)."""
    result = {"model": model_path, "out": out_path, "imgsz": int(imgsz),
              "status": "skipped", "size_bytes": None, "seconds": None,
              "error": None, "onnxruntime_ok": None}
    try:
        from ultralytics import YOLO
    except Exception as e:
        result["error"] = ("thieu ultralytics — chay: "
                           "pip install ultralytics (Windows, venv) "
                           f"roi chay lai ({e})")
        return result
    if not os.path.exists(model_path):
        result["error"] = (f"khong thay {model_path} — lan dau chay app.py "
                           "se tu tai ve (~6 MB), hoac tai tay tu "
                           "https://github.com/ultralytics/assets/releases")
        return result
    t0 = time.perf_counter()
    try:
        model = YOLO(model_path)
        exported = model.export(format="onnx", imgsz=int(imgsz),
                                dynamic=False)
    except Exception as e:
        result["status"] = "failed"
        result["error"] = str(e)
        return result
    result["seconds"] = time.perf_counter() - t0
    # ultralytics tra ve duong dan file onnx (thuong cung thu muc model).
    if exported and os.path.exists(str(exported)) and str(exported) != out_path:
        try:
            import shutil
            shutil.copyfile(str(exported), out_path)
        except Exception:
            out_path = str(exported)
    if os.path.exists(out_path):
        result["status"] = "ok"
        result["size_bytes"] = os.path.getsize(out_path)
        result["out"] = out_path
    else:
        result["status"] = "failed"
        result["error"] = f"export xong nhung khong thay file {out_path}"
    # Kiem tra nhanh bang ONNX Runtime neu co (chay 1 anh gia).
    try:
        import onnxruntime as ort
        import numpy as np
        sess = ort.InferenceSession(out_path,
                                    providers=["CPUExecutionProvider"])
        dummy = np.zeros((1, 3, int(imgsz), int(imgsz)), dtype=np.float32)
        out = sess.run(None, {sess.get_inputs()[0].name: dummy})
        result["onnxruntime_ok"] = bool(out and len(out) > 0)
    except Exception as e:
        result["onnxruntime_ok"] = False
        result.setdefault("error", f"ONNX Runtime kiem tra loi: {e}")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description="Xuat YOLO sang ONNX (Camera AI v6)")
    ap.add_argument("--model", default="yolov8n.pt")
    ap.add_argument("--out", default="yolov8n.onnx")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--check", default=None,
                    help="chi kiem tra file ONNX co san (khong xuat lai)")
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    if args.check:
        ok = os.path.exists(args.check)
        print(f"{args.check}: {'co, ' + str(os.path.getsize(args.check)) + ' byte' if ok else 'KHONG THAY'}")
        return 0 if ok else 2
    print(f"Xuat {args.model} -> {args.out} (imgsz={args.imgsz}) ...")
    res = export_model(args.model, args.out, args.imgsz)
    print(f"Trang thai: {res['status']}")
    if res["size_bytes"]:
        print(f"Kich thuoc: {res['size_bytes'] / 1e6:.1f} MB, "
              f"mat {res['seconds']:.1f} giay")
    if res["onnxruntime_ok"] is True:
        print("Kiem tra ONNX Runtime: chay duoc (dummy input).")
    elif res["onnxruntime_ok"] is False:
        print("Kiem tra ONNX Runtime: CHUA chay duoc "
              "(thieu onnxruntime hoac file loi — xem error).")
    if res["error"]:
        print(f"Ghi chu: {res['error']}")
    print("Luu y giay phep: file ONNX nay van la weights Ultralytics, "
          "van AGPL-3.0 — xuat ONNX khong 'rua' duoc license (xem "
          "NEXT_LOOP.md §2.3). App van dung PyTorch cho toi khi do xong.")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2, ensure_ascii=False)
        print(f"Da ghi {args.json}")
    return 0 if res["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
