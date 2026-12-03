# tracker.py — Theo doi nhieu nguoi cung luc (v14).
#
# Truoc v14 app chi theo doi hop nguoi LON NHAT (1 DetectorState
# toan cuc): 1 nguoi nam tren giuong trong khi nguoi khac di lai
# trong phong se lam loan dong ho te nga / khong cu dong / vung
# (tam nhay qua lai giua 2 nguoi -> reset lien tuc).
#
# PersonTracker giu 1 DetectorState RIENG cho moi nguoi (track):
# - Ghe noi hop moi vao track cu bang IoU (> 0.3, tham lam theo
#   IoU giam dan) -> id on dinh qua cac frame.
# - Moi track co dong ho te nga / ra khoi vung / khong cu dong
#   rieng, khong lan nhau.
# - Track mat hop thi van goi update(None) de chay logic "bien mat"
#   cua DetectorState (grace 15 frame + bao roi vung khi bien mat
#   lau), xoa han sau 30 frame mat lien tiep.
# - Tin hieu MediaPipe Pose chi ap cho track co hop LON NHAT
#   (Pose chi nhan 1 nguoi / frame).
# - Canh bao ghi ten track ("Nguoi 1", "Nguoi 2") khi co > 1 nguoi
#   trong khung hinh; 1 nguoi thi text giu nguyen nhu cu.
#
# Thuan tuy (khong phu thuoc Tkinter / webcam / YOLO) nen test
# headless duoc bang hop gia. Nguong goc (FALL_TIME, OUT_TIME...)
# khong doi — moi track dung dung 1 DetectorState voi tham so cu.
from fall_detection import box_iou

# IoU toi thieu de coi hop moi la cung 1 nguoi voi track cu.
MATCH_IOU = 0.3
# So frame mat hop lien tiep thi xoa track (o ~10 frame detect/giay
# thi ~3 giay; dai hon grace 15 frame cua DetectorState de logic
# "bien mat -> roi vung" kip chay truoc khi track bien mat).
MAX_MISSED_FRAMES = 30


class PersonTracker:
    """Theo doi nhieu nguoi, moi nguoi 1 DetectorState rieng.

    state_factory: callable() -> DetectorState moi (chua co vung;
        tracker se day vung hien tai vao moi state khi tao + khi
        user ve lai vung qua update_zone).
    """

    def __init__(self, state_factory, match_iou=MATCH_IOU,
                 max_missed=MAX_MISSED_FRAMES):
        self._factory = state_factory
        self.match_iou = float(match_iou)
        self.max_missed = int(max_missed)
        self._tracks = {}  # tid -> {"state", "box", "missed"}
        self._next_id = 1
        # So nguoi dang thay o frame vua update xong (co hop).
        self.active_count = 0
        # Vung an toan hien tai (day xuong moi state).
        self._zone = None
        self._polygon = []
        self._bed = []

    def reset(self):
        """Xoa het track (doi camera / dung giam sat)."""
        self._tracks.clear()
        self._next_id = 1
        self.active_count = 0

    def update_zone(self, safe_zone, safe_polygon, bed_zone):
        """Cap nhat vung an toan cho MOI track hien co va cho track
        moi tao sau nay (user ve lai vung giua luc dang giam sat)."""
        self._zone = tuple(safe_zone) if safe_zone else None
        self._polygon = [list(p) for p in (safe_polygon or [])]
        self._bed = list(bed_zone or [])
        for tr in self._tracks.values():
            self._apply_zone(tr["state"])

    def _apply_zone(self, state):
        if self._zone is not None:
            state.safe_zone = self._zone
        state.safe_polygon = list(self._polygon)
        state.bed_zone = list(self._bed)

    def _new_track(self, box):
        state = self._factory()
        self._apply_zone(state)
        tid = self._next_id
        self._next_id += 1
        self._tracks[tid] = {"state": state, "box": box, "missed": 0}
        return tid

    def person_label(self, track_id):
        """Ten goi trong canh bao: 'Nguoi 2 ' khi co > 1 nguoi,
        '' khi chi co 1 nguoi (giu nguyen text cu)."""
        if self.active_count > 1:
            return f"Người {track_id} "
        return ""

    def update(self, boxes, frame_w, frame_h, now, pose_lying=None):
        """Cap nhat moi track voi danh sach hop nguoi frame nay.
        boxes: list (x1, y1, x2, y2) (da loc thu vat).
        Tra list [{"track_id", "box" (tuple hoac None),
        "state" (dict DetectorState.update, them track_id),
        "state_obj" (doi tuong DetectorState cua track)}]
        sap theo track_id. Track mat hop van co mat trong list
        (box=None) cho toi khi bi xoa."""
        boxes = [tuple(b[:4]) for b in (boxes or [])]

        # Ghe noi: cap (track cu, hop moi) co IoU > nguong, tham
        # lam theo IoU giam dan (cap tot nhat ghe truoc).
        pairs = []
        for tid, tr in self._tracks.items():
            if tr["box"] is None:
                continue
            for i, b in enumerate(boxes):
                iou = box_iou(tr["box"], b)
                if iou > self.match_iou:
                    pairs.append((iou, tid, i))
        pairs.sort(key=lambda p: -p[0])
        used_tracks, used_boxes = set(), set()
        assign = {}  # tid -> chi so hop moi
        for _iou, tid, i in pairs:
            if tid in used_tracks or i in used_boxes:
                continue
            used_tracks.add(tid)
            used_boxes.add(i)
            assign[tid] = i

        # Hop lon nhat duoc huong tin hieu pose (MediaPipe chi nhan
        # 1 nguoi / frame, thuong la nguoi gan camera nhat).
        largest_i = None
        largest_area = 0
        for i, b in enumerate(boxes):
            area = (b[2] - b[0]) * (b[3] - b[1])
            if area > largest_area:
                largest_area = area
                largest_i = i

        results = []
        handled = set()
        # Track cu co hop moi.
        for tid, i in assign.items():
            tr = self._tracks[tid]
            tr["box"] = boxes[i]
            tr["missed"] = 0
            handled.add(tid)
            pose = pose_lying if i == largest_i else None
            st = tr["state"].update(boxes[i], frame_w, frame_h, now,
                                    pose_lying=pose)
            st["track_id"] = tid
            results.append({"track_id": tid, "box": boxes[i],
                            "state": st, "state_obj": tr["state"]})
        # Hop moi chua ghe -> track moi.
        for i, b in enumerate(boxes):
            if i in used_boxes:
                continue
            tid = self._new_track(b)
            handled.add(tid)
            pose = pose_lying if i == largest_i else None
            st = self._tracks[tid]["state"].update(
                b, frame_w, frame_h, now, pose_lying=pose)
            st["track_id"] = tid
            results.append({"track_id": tid, "box": b, "state": st,
                            "state_obj": self._tracks[tid]["state"]})
        # Track mat hop: goi update(None) de chay logic "bien mat"
        # cua DetectorState (grace + bao roi vung khi bien mat lau),
        # xoa han sau max_missed frame mat lien tiep.
        for tid, tr in list(self._tracks.items()):
            if tid in handled:
                continue
            tr["missed"] += 1
            tr["box"] = None
            st = tr["state"].update(None, frame_w, frame_h, now)
            st["track_id"] = tid
            if tr["missed"] >= self.max_missed:
                del self._tracks[tid]
            else:
                results.append({"track_id": tid, "box": None,
                                "state": st, "state_obj": tr["state"]})
        results.sort(key=lambda r: r["track_id"])
        self.active_count = sum(1 for r in results
                                if r["box"] is not None)
        return results
