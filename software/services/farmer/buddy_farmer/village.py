"""The village's own work in a session (#105, #108), in Dev's order: a clean village first (graves, obstacles: right
after the session's zoom, before the collection), then the upgrade round (export, Laboratory, Town Hall, new
pieces, the planner's steps, walls, the TH's layout); a Builder's Hut once the gems pay for it and Dev said yes
(#106). Built from the config by `from_config`; the session asks
`clean()` and `spend()` and reads the HUD again when one returns True.
"""

from .bases import Bases
from .config import Config
from .huts import Huts
from .obstacles import Obstacles, export_left
from .questions import HUT, TOWN_HALL, Question
from .upgrades import UpgradeConfig, Upgrades, load_gamedata


class Village:
    def __init__(self, obstacles: Obstacles | None = None, upgrades: Upgrades | None = None,
                 huts: Huts | None = None):
        self.obstacles, self.upgrades, self.huts = obstacles, upgrades, huts

    @classmethod
    def from_config(cls, session, cfg: Config, log=print) -> "Village | None":
        if cfg.upgrades != "on":
            return None
        gd = load_gamedata(cfg.gamedata_dir)
        if gd is None:
            log(f"upgrades on, but no game data in {cfg.gamedata_dir}: obstacles only")
        ups = None if gd is None else Upgrades(session, UpgradeConfig(gd, cfg.village_file, cfg.th_yes,
                                                                          Question.of(cfg.data_dir, TOWN_HALL),
                                                                          finishes_file=cfg.finishes_file,
                                                                          plan_file=cfg.plan_file,
                                                                          pace_file=cfg.pace_file,
                                                                          model_file=cfg.model_file,
                                                                          gold_reserve=cfg.scout_gold_min
                                                                          if cfg.mode in ("scout", "farm") else 0),
                                               Bases(session, cfg.data_dir / "bases-state.json"))
        huts = None if gd is None else Huts(session, gd.hut_price, cfg.data_dir / HUT.file)
        return cls(Obstacles(session, left=lambda: export_left(cfg.village_file, session.store)), ups, huts)

    def clean(self) -> bool:
        """Graves and obstacles, when due; True if something went."""
        return self.obstacles is not None and self.obstacles.due() and self.obstacles.run() > 0

    def huts_due(self, gems: int | None, builders: tuple[int, int] | None) -> bool:
        """The next Builder's Hut: asked, or bought after Dev's yes (#106)."""
        return self.huts is not None and self.huts.due(gems, builders)

    def spend_due(self, builders: tuple[int, int] | None, lab: tuple[int, int] | None = None) -> bool:
        return self.upgrades is not None and self.upgrades.due(builders, lab)

    def spend(self) -> None:
        if self.upgrades is not None:
            self.upgrades.run()
