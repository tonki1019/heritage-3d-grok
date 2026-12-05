from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class StandParams:
    clear: float = 1.6
    wall: float = 3.2
    floor_t: float = 3.0
    socket_h: float = 8.0
    phone_len: float = 18.0
    phone_h: float = 12.0
    lip_h: float = 6.0
    extra_margin: float = 0.0
    include_phone: bool = True
    include_pen_tray: bool = False

    def clamp(self) -> "StandParams":
        self.clear = float(min(max(self.clear, 0.4), 12.0))
        self.wall = float(min(max(self.wall, 1.6), 12.0))
        self.floor_t = float(min(max(self.floor_t, 1.5), 20.0))
        self.socket_h = float(min(max(self.socket_h, 3.0), 40.0))
        self.phone_len = float(min(max(self.phone_len, 10.0), 60.0))
        self.phone_h = float(min(max(self.phone_h, 6.0), 30.0))
        self.lip_h = float(min(max(self.lip_h, 2.0), 20.0))
        self.extra_margin = float(min(max(self.extra_margin, 0.0), 30.0))
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "StandParams":
        if not data:
            return cls()
        allowed = {k: data[k] for k in cls().__dict__.keys() if k in data}
        return cls(**allowed).clamp()
