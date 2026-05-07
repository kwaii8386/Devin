import json


class BuilderAgent:
    def __init__(
        self,
        use_llm: bool = False,
        llm_model: str = "gemma4:latest",
        llm_host: str = "http://localhost:11434",
    ):
        self.use_llm = use_llm
        self.llm_model = llm_model
        self.llm_host = llm_host

    def run(self, plan, spec=None):
        project_type = plan.get("project_type", "python_cli")
        use_scaffold = bool(plan.get("use_scaffold", False))
        engine = ""
        if isinstance(spec, dict):
            engine = spec.get("engine") or ""
        if not engine:
            engine = plan.get("engine") or ""

        if self.use_llm and spec is not None:
            llm_result = self._build_with_llm(plan, spec)
            if llm_result.get("files"):
                return self._apply_spec(llm_result, spec)

        if project_type == "python_game":
            if engine == "ursina":
                return self._apply_spec(self._wrap_files(self._build_ursina_game()), spec)
            return self._apply_spec(self._wrap_files(self._build_game_project()), spec)
        if project_type == "nextjs_app":
            return self._apply_spec(self._build_nextjs(plan, use_scaffold), spec)
        if project_type == "dotnet_console":
            return self._apply_spec(self._build_dotnet_console(plan, use_scaffold), spec)
        if project_type == "dotnet_webapi":
            return self._apply_spec(self._build_dotnet_webapi(plan, use_scaffold), spec)

        if project_type == "fastapi_react":
            return self._apply_spec(self._wrap_files(self._build_fastapi(serve_frontend=True)), spec)
        if project_type == "fastapi_api":
            return self._apply_spec(self._wrap_files(self._build_fastapi(serve_frontend=False)), spec)

        return self._apply_spec(self._wrap_files(self._build_cli()), spec)

    def _build_cli(self):
        return {
            "README.md": (
                "# CLI Project\n\n"
                "A simple todo CLI with JSON storage.\n"
            ),
            "requirements.txt": "# no external dependencies\n",
            "data.json": "[]\n",
            "main.py": (
                "from cli import run_cli\n\n"
                "def main():\n"
                "    run_cli()\n\n"
                "if __name__ == \"__main__\":\n"
                "    main()\n"
            ),
            "cli.py": (
                "import argparse\n"
                "from storage import load_items, save_items\n"
                "from models import TodoItem\n\n"
                "def run_cli():\n"
                "    parser = build_parser()\n"
                "    args = parser.parse_args()\n"
                "    dispatch(args)\n\n"
                "def build_parser():\n"
                "    parser = argparse.ArgumentParser(description=\"Todo CLI\")\n"
                "    sub = parser.add_subparsers(dest=\"command\", required=True)\n\n"
                "    add_cmd = sub.add_parser(\"add\", help=\"Add a todo\")\n"
                "    add_cmd.add_argument(\"title\")\n\n"
                "    list_cmd = sub.add_parser(\"list\", help=\"List todos\")\n"
                "    list_cmd.add_argument(\"--all\", action=\"store_true\")\n\n"
                "    done_cmd = sub.add_parser(\"done\", help=\"Mark todo done\")\n"
                "    done_cmd.add_argument(\"id\", type=int)\n\n"
                "    remove_cmd = sub.add_parser(\"remove\", help=\"Remove todo\")\n"
                "    remove_cmd.add_argument(\"id\", type=int)\n\n"
                "    return parser\n\n"
                "def dispatch(args):\n"
                "    items = load_items()\n\n"
                "    if args.command == \"add\":\n"
                "        next_id = max([item[\"id\"] for item in items], default=0) + 1\n"
                "        item = TodoItem(id=next_id, title=args.title)\n"
                "        items.append(item.to_dict())\n"
                "        save_items(items)\n"
                "        print(f\"Added: {item.title} (#{item.id})\")\n"
                "        return\n\n"
                "    if args.command == \"list\":\n"
                "        for item in items:\n"
                "            if not args.all and item.get(\"done\"):\n"
                "                continue\n"
                "            status = \"done\" if item.get(\"done\") else \"open\"\n"
                "            print(f\"#{item['id']}: {item['title']} ({status})\")\n"
                "        return\n\n"
                "    if args.command == \"done\":\n"
                "        for item in items:\n"
                "            if item[\"id\"] == args.id:\n"
                "                item[\"done\"] = True\n"
                "                save_items(items)\n"
                "                print(f\"Completed: #{item['id']}\")\n"
                "                return\n"
                "        print(\"Todo not found\")\n"
                "        return\n\n"
                "    if args.command == \"remove\":\n"
                "        new_items = [item for item in items if item[\"id\"] != args.id]\n"
                "        if len(new_items) == len(items):\n"
                "            print(\"Todo not found\")\n"
                "            return\n"
                "        save_items(new_items)\n"
                "        print(f\"Removed: #{args.id}\")\n"
            ),
            "storage.py": (
                "import json\n"
                "from pathlib import Path\n"
                "from typing import List, Dict\n\n"
                "DATA_FILE = Path(__file__).resolve().parent / \"data.json\"\n\n"
                "def load_items() -> List[Dict]:\n"
                "    if not DATA_FILE.exists():\n"
                "        return []\n"
                "    with DATA_FILE.open(\"r\", encoding=\"utf-8\") as handle:\n"
                "        return json.load(handle)\n\n"
                "def save_items(items: List[Dict]) -> None:\n"
                "    with DATA_FILE.open(\"w\", encoding=\"utf-8\") as handle:\n"
                "        json.dump(items, handle, indent=2)\n"
            ),
            "models.py": (
                "from dataclasses import dataclass, asdict\n\n"
                "@dataclass\n"
                "class TodoItem:\n"
                "    id: int\n"
                "    title: str\n"
                "    done: bool = False\n\n"
                "    def to_dict(self):\n"
                "        return asdict(self)\n"
            ),
        }

    def _build_game_project(self):
        return {
            "README.md": (
                "# Python Game Project\n\n"
                "A simple dodger game with pygame graphics and CLI fallback.\n\n"
                "## Run\n\n"
                "```\n"
                "python main.py\n"
                "```\n\n"
                "If pygame is not available, the game runs in CLI mode automatically.\n"
            ),
            "requirements.txt": "# Optional graphics\npygame>=2.5.0\n",
            "high_score.json": "{\"high_score\": 0}\n",
            "main.py": (
                "from game.engine import run\n\n"
                "def main():\n"
                "    run()\n\n"
                "if __name__ == \"__main__\":\n"
                "    main()\n"
            ),
            "game/__init__.py": "",
            "game/player.py": (
                "class Player:\n"
                "    def __init__(self, x: int, y: int):\n"
                "        self.x = x\n"
                "        self.y = y\n\n"
                "    def move(self, dx: int, width: int) -> None:\n"
                "        self.x = max(0, min(width - 1, self.x + dx))\n"
            ),
            "game/enemy.py": (
                "class Enemy:\n"
                "    def __init__(self, x: int, y: int, speed: int = 1):\n"
                "        self.x = x\n"
                "        self.y = y\n"
                "        self.speed = speed\n\n"
                "    def step(self) -> None:\n"
                "        self.y += self.speed\n"
            ),
            "game/logic.py": (
                "import json\n"
                "import random\n"
                "from dataclasses import dataclass, field\n"
                "from pathlib import Path\n"
                "from typing import List\n\n"
                "from game.player import Player\n"
                "from game.enemy import Enemy\n\n"
                "@dataclass\n"
                "class GameState:\n"
                "    width: int\n"
                "    height: int\n"
                "    player: Player\n"
                "    enemies: List[Enemy] = field(default_factory=list)\n"
                "    score: int = 0\n"
                "    level: int = 1\n"
                "    tick: int = 0\n"
                "    paused: bool = False\n"
                "    game_over: bool = False\n"
                "    high_score: int = 0\n\n"
                "def create_state(width: int, height: int, high_score: int) -> GameState:\n"
                "    player = Player(x=width // 2, y=height - 1)\n"
                "    return GameState(width=width, height=height, player=player, high_score=high_score)\n\n"
                "def step_state(state: GameState, move: int) -> None:\n"
                "    if move:\n"
                "        state.player.move(move, state.width)\n\n"
                "    state.tick += 1\n"
                "    if state.score > 0 and state.score % 20 == 0:\n"
                "        state.level = min(10, 1 + state.score // 20)\n\n"
                "    spawn_rate = max(8 - state.level, 2)\n"
                "    if state.tick % spawn_rate == 0:\n"
                "        spawn_enemy(state)\n\n"
                "    for enemy in state.enemies:\n"
                "        enemy.step()\n\n"
                "    survivors = []\n"
                "    for enemy in state.enemies:\n"
                "        if enemy.y >= state.height:\n"
                "            state.score += 1\n"
                "        else:\n"
                "            survivors.append(enemy)\n"
                "    state.enemies = survivors\n\n"
                "    for enemy in state.enemies:\n"
                "        if enemy.x == state.player.x and enemy.y == state.player.y:\n"
                "            state.game_over = True\n"
                "            break\n\n"
                "    if state.game_over and state.score > state.high_score:\n"
                "        state.high_score = state.score\n\n"
                "def spawn_enemy(state: GameState) -> None:\n"
                "    x = random.randint(0, state.width - 1)\n"
                "    speed = 1 + (state.level // 4)\n"
                "    state.enemies.append(Enemy(x=x, y=0, speed=speed))\n\n"
                "def load_high_score(path: Path) -> int:\n"
                "    if not path.exists():\n"
                "        return 0\n"
                "    try:\n"
                "        data = json.loads(path.read_text(encoding=\"utf-8\"))\n"
                "        return int(data.get(\"high_score\", 0))\n"
                "    except (ValueError, json.JSONDecodeError):\n"
                "        return 0\n\n"
                "def save_high_score(path: Path, value: int) -> None:\n"
                "    path.write_text(json.dumps({\"high_score\": value}, indent=2), encoding=\"utf-8\")\n"
            ),
            "game/engine.py": (
                "import os\n"
                "import time\n"
                "from pathlib import Path\n\n"
                "from game.logic import create_state, step_state, load_high_score, save_high_score\n\n"
                "HIGH_SCORE_FILE = Path(__file__).resolve().parents[1] / \"high_score.json\"\n\n"
                "def run() -> None:\n"
                "    try:\n"
                "        import pygame\n"
                "        PygameEngine(pygame).run()\n"
                "    except ImportError:\n"
                "        print(\"pygame not available, using CLI mode\")\n"
                "        CliEngine().run()\n\n"
                "class PygameEngine:\n"
                "    def __init__(self, pygame_module):\n"
                "        self.pg = pygame_module\n"
                "        self.cell = 32\n"
                "        self.width = 20\n"
                "        self.height = 15\n"
                "        self.screen = None\n"
                "        self.clock = None\n"
                "        self.font = None\n\n"
                "    def run(self):\n"
                "        self.pg.init()\n"
                "        self.screen = self.pg.display.set_mode((self.width * self.cell, self.height * self.cell))\n"
                "        self.pg.display.set_caption(\"Dodger\")\n"
                "        self.clock = self.pg.time.Clock()\n"
                "        self.font = self.pg.font.SysFont(None, 24)\n\n"
                "        state = self._new_state()\n"
                "        running = True\n\n"
                "        while running:\n"
                "            move = 0\n"
                "            for event in self.pg.event.get():\n"
                "                if event.type == self.pg.QUIT:\n"
                "                    running = False\n"
                "                elif event.type == self.pg.KEYDOWN:\n"
                "                    if event.key == self.pg.K_LEFT:\n"
                "                        move = -1\n"
                "                    elif event.key == self.pg.K_RIGHT:\n"
                "                        move = 1\n"
                "                    elif event.key == self.pg.K_p:\n"
                "                        state.paused = not state.paused\n"
                "                    elif event.key == self.pg.K_r and state.game_over:\n"
                "                        state = self._new_state(state.high_score)\n\n"
                "            if not state.paused and not state.game_over:\n"
                "                step_state(state, move)\n"
                "            self._render(state)\n"
                "            self.clock.tick(10 + state.level)\n\n"
                "        save_high_score(HIGH_SCORE_FILE, state.high_score)\n"
                "        self.pg.quit()\n\n"
                "    def _new_state(self, high_score: int = 0):\n"
                "        stored = load_high_score(HIGH_SCORE_FILE)\n"
                "        return create_state(self.width, self.height, max(high_score, stored))\n\n"
                "    def _render(self, state):\n"
                "        self.screen.fill((20, 20, 30))\n"
                "        for enemy in state.enemies:\n"
                "            rect = self.pg.Rect(enemy.x * self.cell, enemy.y * self.cell, self.cell, self.cell)\n"
                "            self.pg.draw.rect(self.screen, (200, 60, 60), rect)\n\n"
                "        player_rect = self.pg.Rect(state.player.x * self.cell, state.player.y * self.cell, self.cell, self.cell)\n"
                "        self.pg.draw.rect(self.screen, (80, 200, 120), player_rect)\n\n"
                "        info = f\"Score: {state.score}  Level: {state.level}  High: {state.high_score}\"\n"
                "        label = self.font.render(info, True, (240, 240, 240))\n"
                "        self.screen.blit(label, (10, 10))\n\n"
                "        if state.paused:\n"
                "            pause = self.font.render(\"Paused (P)\", True, (240, 240, 240))\n"
                "            self.screen.blit(pause, (10, 40))\n\n"
                "        if state.game_over:\n"
                "            over = self.font.render(\"Game Over - Press R to restart\", True, (255, 200, 200))\n"
                "            self.screen.blit(over, (10, 70))\n\n"
                "        self.pg.display.flip()\n\n"
                "class CliEngine:\n"
                "    def __init__(self):\n"
                "        self.width = 20\n"
                "        self.height = 10\n\n"
                "    def run(self):\n"
                "        state = self._new_state()\n"
                "        with TerminalMode():\n"
                "            while True:\n"
                "                move = 0\n"
                "                key = read_key()\n"
                "                if key in (\"a\", \"left\"):\n"
                "                    move = -1\n"
                "                elif key in (\"d\", \"right\"):\n"
                "                    move = 1\n"
                "                elif key == \"p\":\n"
                "                    state.paused = not state.paused\n"
                "                elif key == \"r\" and state.game_over:\n"
                "                    state = self._new_state(state.high_score)\n\n"
                "                if not state.paused and not state.game_over:\n"
                "                    step_state(state, move)\n\n"
                "                self._render(state)\n\n"
                "                if state.game_over:\n"
                "                    save_high_score(HIGH_SCORE_FILE, state.high_score)\n\n"
                "                time.sleep(0.15)\n\n"
                "    def _new_state(self, high_score: int = 0):\n"
                "        stored = load_high_score(HIGH_SCORE_FILE)\n"
                "        return create_state(self.width, self.height, max(high_score, stored))\n\n"
                "    def _render(self, state):\n"
                "        clear_screen()\n"
                "        grid = [[\".\" for _ in range(state.width)] for _ in range(state.height)]\n"
                "        for enemy in state.enemies:\n"
                "            if 0 <= enemy.y < state.height:\n"
                "                grid[enemy.y][enemy.x] = \"*\"\n"
                "        grid[state.player.y][state.player.x] = \"P\"\n\n"
                "        print(\"Dodger - A/D to move, P pause, R restart\")\n"
                "        print(f\"Score: {state.score}  Level: {state.level}  High: {state.high_score}\")\n\n"
                "        for row in grid:\n"
                "            print(\" \".join(row))\n\n"
                "        if state.game_over:\n"
                "            print(\"Game Over - Press R to restart\")\n\n"
                "def clear_screen():\n"
                "    os.system(\"cls\" if os.name == \"nt\" else \"clear\")\n\n"
                "class TerminalMode:\n"
                "    def __enter__(self):\n"
                "        if os.name == \"nt\":\n"
                "            return self\n"
                "        import sys\n"
                "        import termios\n"
                "        import tty\n"
                "        self.fd = sys.stdin.fileno()\n"
                "        self.old = termios.tcgetattr(self.fd)\n"
                "        tty.setcbreak(self.fd)\n"
                "        return self\n\n"
                "    def __exit__(self, exc_type, exc_value, traceback):\n"
                "        if os.name == \"nt\":\n"
                "            return\n"
                "        import termios\n"
                "        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)\n\n"
                "def read_key():\n"
                "    if os.name == \"nt\":\n"
                "        import msvcrt\n"
                "        if msvcrt.kbhit():\n"
                "            ch = msvcrt.getwch()\n"
                "            if ch in (\"\\x00\", \"\\xe0\"):\n"
                "                ch2 = msvcrt.getwch()\n"
                "                if ch2 == \"K\":\n"
                "                    return \"left\"\n"
                "                if ch2 == \"M\":\n"
                "                    return \"right\"\n"
                "                return None\n"
                "            return ch.lower()\n"
                "        return None\n"
                "    try:\n"
                "        import sys\n"
                "        import select\n"
                "        if select.select([sys.stdin], [], [], 0)[0]:\n"
                "            ch = sys.stdin.read(1)\n"
                "            if ch == \"\\x1b\":\n"
                "                seq = sys.stdin.read(2)\n"
                "                if seq == \"[D\":\n"
                "                    return \"left\"\n"
                "                if seq == \"[C\":\n"
                "                    return \"right\"\n"
                "                return None\n"
                "            return ch.lower()\n"
                "        return None\n"
                "    except Exception:\n"
                "        return None\n"
            ),
        }

    def _build_ursina_game(self):
        return {
            "README.md": (
                "# Voxel Sandbox MVP\n\n"
                "Minimal voxel sandbox MVP built with Ursina.\n\n"
                "## Controls\n\n"
                "- WASD to move, Space to jump\n"
                "- Left click: mine block\n"
                "- Right click: place block\n"
                "- F5: save world\n"
                "- F9: load world\n\n"
                "## Run\n\n"
                "```\n"
                "python main.py\n"
                "```\n"
            ),
            "requirements.txt": "ursina\n",
            "main.py": (
                "from game.app import run\n\n"
                "if __name__ == \"__main__\":\n"
                "    run()\n"
            ),
            "game/__init__.py": "",
            "game/config.py": (
                "CHUNK_SIZE = 8\n"
                "VIEW_DISTANCE = 2\n"
                "GROUND_HEIGHT = 0\n"
            ),
            "game/blocks.py": (
                "from ursina import Entity, color\n\n"
                "BLOCK_COLORS = {\n"
                "    'grass': color.lime,\n"
                "    'stone': color.gray,\n"
                "}\n\n"
                "class Voxel(Entity):\n"
                "    def __init__(self, position, block_type='grass'):\n"
                "        super().__init__(\n"
                "            model='cube',\n"
                "            color=BLOCK_COLORS.get(block_type, color.white),\n"
                "            position=position,\n"
                "            collider='box',\n"
                "        )\n"
                "        self.block_type = block_type\n"
            ),
            "game/world.py": (
                "from ursina import Vec3, destroy, mouse\n"
                "from game.blocks import Voxel\n"
                "from game.config import CHUNK_SIZE, VIEW_DISTANCE, GROUND_HEIGHT\n\n"
                "class World:\n"
                "    def __init__(self, chunk_size=CHUNK_SIZE, view_distance=VIEW_DISTANCE):\n"
                "        self.chunk_size = chunk_size\n"
                "        self.view_distance = view_distance\n"
                "        self.blocks = {}\n"
                "        self.entities = {}\n"
                "        self.loaded_chunks = set()\n\n"
                "    def update(self, player_pos):\n"
                "        cx, cz = self._chunk_coords(player_pos)\n"
                "        needed = set()\n"
                "        for dx in range(-self.view_distance, self.view_distance + 1):\n"
                "            for dz in range(-self.view_distance, self.view_distance + 1):\n"
                "                needed.add((cx + dx, cz + dz))\n\n"
                "        for chunk in needed - self.loaded_chunks:\n"
                "            self._load_chunk(chunk)\n\n"
                "        for chunk in list(self.loaded_chunks - needed):\n"
                "            self._unload_chunk(chunk)\n\n"
                "    def mine(self):\n"
                "        target = mouse.hovered_entity\n"
                "        if not target:\n"
                "            return\n"
                "        pos = self._vec_to_key(target.position)\n"
                "        if pos in self.entities:\n"
                "            destroy(self.entities[pos])\n"
                "            del self.entities[pos]\n"
                "        if pos in self.blocks:\n"
                "            del self.blocks[pos]\n\n"
                "    def place(self):\n"
                "        target = mouse.hovered_entity\n"
                "        if not target:\n"
                "            return\n"
                "        pos = self._vec_to_key(target.position + mouse.normal)\n"
                "        if pos in self.entities:\n"
                "            return\n"
                "        self.blocks[pos] = 'grass'\n"
                "        self.entities[pos] = Voxel(position=Vec3(*pos), block_type='grass')\n\n"
                "    def load_from_blocks(self, blocks):\n"
                "        self.blocks = blocks\n"
                "        for entity in list(self.entities.values()):\n"
                "            destroy(entity)\n"
                "        self.entities = {}\n"
                "        self.loaded_chunks = set()\n\n"
                "    def _load_chunk(self, chunk):\n"
                "        cx, cz = chunk\n"
                "        start_x = cx * self.chunk_size\n"
                "        start_z = cz * self.chunk_size\n"
                "        for x in range(start_x, start_x + self.chunk_size):\n"
                "            for z in range(start_z, start_z + self.chunk_size):\n"
                "                pos = (x, GROUND_HEIGHT, z)\n"
                "                if pos not in self.blocks:\n"
                "                    self.blocks[pos] = 'grass'\n"
                "                if pos not in self.entities:\n"
                "                    self.entities[pos] = Voxel(position=Vec3(*pos), block_type=self.blocks[pos])\n"
                "        self.loaded_chunks.add(chunk)\n\n"
                "    def _unload_chunk(self, chunk):\n"
                "        cx, cz = chunk\n"
                "        start_x = cx * self.chunk_size\n"
                "        start_z = cz * self.chunk_size\n"
                "        for x in range(start_x, start_x + self.chunk_size):\n"
                "            for z in range(start_z, start_z + self.chunk_size):\n"
                "                pos = (x, GROUND_HEIGHT, z)\n"
                "                if pos in self.entities:\n"
                "                    destroy(self.entities[pos])\n"
                "                    del self.entities[pos]\n"
                "        if chunk in self.loaded_chunks:\n"
                "            self.loaded_chunks.remove(chunk)\n\n"
                "    def _chunk_coords(self, pos):\n"
                "        x = int(round(pos.x))\n"
                "        z = int(round(pos.z))\n"
                "        return (x // self.chunk_size, z // self.chunk_size)\n\n"
                "    def _vec_to_key(self, vec):\n"
                "        return (int(round(vec.x)), int(round(vec.y)), int(round(vec.z)))\n"
            ),
            "game/player.py": (
                "from ursina.prefabs.first_person_controller import FirstPersonController\n\n"
                "def create_player():\n"
                "    player = FirstPersonController()\n"
                "    player.y = 3\n"
                "    player.cursor.visible = True\n"
                "    return player\n"
            ),
            "game/save.py": (
                "import json\n"
                "from pathlib import Path\n\n"
                "DEFAULT_PATH = Path('world.json')\n\n"
                "def save_world(world, path=DEFAULT_PATH):\n"
                "    data = [{\"pos\": list(pos), \"type\": block} for pos, block in world.blocks.items()]\n"
                "    path.write_text(json.dumps(data, indent=2), encoding='utf-8')\n\n"
                "def load_world(path=DEFAULT_PATH):\n"
                "    if not path.exists():\n"
                "        return {}\n"
                "    data = json.loads(path.read_text(encoding='utf-8'))\n"
                "    blocks = {}\n"
                "    for item in data:\n"
                "        pos = tuple(item.get('pos', [0, 0, 0]))\n"
                "        blocks[pos] = item.get('type', 'grass')\n"
                "    return blocks\n"
            ),
            "game/ui.py": (
                "from ursina import Text\n\n"
                "class Hud:\n"
                "    def __init__(self):\n"
                "        self.label = Text(text='Loading...', position=(-0.85, 0.45), scale=1.2)\n\n"
                "    def update(self, world):\n"
                "        self.label.text = f'Blocks: {len(world.blocks)} | Chunks: {len(world.loaded_chunks)}'\n"
            ),
            "game/app.py": (
                "from ursina import Ursina, window\n"
                "from game.world import World\n"
                "from game.player import create_player\n"
                "from game.save import save_world, load_world\n"
                "from game.ui import Hud\n\n"
                "def run():\n"
                "    app = Ursina()\n"
                "    window.title = 'Voxel Sandbox MVP'\n\n"
                "    world = World()\n"
                "    player = create_player()\n"
                "    hud = Hud()\n\n"
                "    blocks = load_world()\n"
                "    if blocks:\n"
                "        world.load_from_blocks(blocks)\n\n"
                "    def update():\n"
                "        world.update(player.position)\n"
                "        hud.update(world)\n\n"
                "    def input(key):\n"
                "        if key == 'left mouse down':\n"
                "            world.mine()\n"
                "        if key == 'right mouse down':\n"
                "            world.place()\n"
                "        if key == 'f5':\n"
                "            save_world(world)\n"
                "        if key == 'f9':\n"
                "            world.load_from_blocks(load_world())\n\n"
                "    app.run()\n"
            ),
        }

    def _apply_spec(self, build: dict, spec: dict):
        if not isinstance(build, dict):
            return build
        files = build.get("files") if "files" in build else build
        if not isinstance(files, dict):
            return build

        if isinstance(spec, dict):
            required = spec.get("file_structure") if isinstance(spec.get("file_structure"), list) else []
            scaffolded = bool(build.get("scaffold"))
            if not scaffolded:
                for path in required:
                    if path not in files:
                        if path.endswith("README.md"):
                            files[path] = "# Project\n"
                        else:
                            files[path] = ""

            deps = spec.get("dependencies") if isinstance(spec.get("dependencies"), list) else []
            project_type = spec.get("project_type") if isinstance(spec.get("project_type"), str) else ""
            if deps and project_type not in ("dotnet_console", "dotnet_webapi", "nextjs_app"):
                files["requirements.txt"] = self._merge_requirements(files.get("requirements.txt", ""), deps)

        if "files" in build:
            build["files"] = files
            return build
        return {"files": files}

    def _merge_requirements(self, content: str, deps: list) -> str:
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        existing = set(lines)
        for dep in deps:
            if dep and dep not in existing:
                lines.append(dep)
                existing.add(dep)
        return "\n".join(lines) + "\n"

    def _build_nextjs(self, plan, use_scaffold: bool):
        project_name = plan.get("project_name", "nextjs-app")
        if use_scaffold:
            return {
                "scaffold": [
                    [
                        "npx",
                        "--yes",
                        "create-next-app@latest",
                        project_name,
                        "--typescript",
                        "--eslint",
                        "--app",
                        "--src-dir",
                        "--no-tailwind",
                        "--use-npm",
                        "--import-alias",
                        "@/*",
                    ]
                ],
                "files": {
                    "README.md": "# Next.js App\n\nGenerated with create-next-app.\n",
                },
            }

        files = {
            "README.md": "# Next.js App\n\nMinimal Next.js app.\n",
            "package.json": (
                "{\n"
                "  \"name\": \"nextjs-app\",\n"
                "  \"private\": true,\n"
                "  \"scripts\": {\n"
                "    \"dev\": \"next dev\",\n"
                "    \"build\": \"next build\",\n"
                "    \"start\": \"next start\",\n"
                "    \"lint\": \"next lint\"\n"
                "  },\n"
                "  \"dependencies\": {\n"
                "    \"next\": \"^14.2.5\",\n"
                "    \"react\": \"^18.2.0\",\n"
                "    \"react-dom\": \"^18.2.0\"\n"
                "  }\n"
                "}\n"
            ),
            "next.config.js": (
                "/** @type {import('next').NextConfig} */\n"
                "const nextConfig = { reactStrictMode: true };\n"
                "module.exports = nextConfig;\n"
            ),
            "app/layout.js": (
                "export const metadata = { title: 'Next App' };\n\n"
                "export default function RootLayout({ children }) {\n"
                "  return (\n"
                "    <html lang=\"en\">\n"
                "      <body style={{ fontFamily: 'Arial, sans-serif', margin: '2rem' }}>\n"
                "        {children}\n"
                "      </body>\n"
                "    </html>\n"
                "  );\n"
                "}\n"
            ),
            "app/page.js": (
                "export default function Home() {\n"
                "  return (\n"
                "    <main>\n"
                "      <h1>Next.js App</h1>\n"
                "      <p>Ready to build.</p>\n"
                "    </main>\n"
                "  );\n"
                "}\n"
            ),
        }
        return self._wrap_files(files)

    def _build_dotnet_console(self, plan, use_scaffold: bool):
        project_name = plan.get("project_name", "DotnetApp")
        if use_scaffold:
            return {
                "scaffold": [["dotnet", "new", "console", "-o", project_name]],
                "files": {
                    "README.md": "# .NET Console App\n\nGenerated with dotnet new.\n",
                },
            }

        files = {
            "README.md": "# .NET Console App\n\nMinimal console app.\n",
            f"{project_name}.csproj": (
                "<Project Sdk=\"Microsoft.NET.Sdk\">\n"
                "  <PropertyGroup>\n"
                "    <OutputType>Exe</OutputType>\n"
                "    <TargetFramework>net8.0</TargetFramework>\n"
                "    <ImplicitUsings>enable</ImplicitUsings>\n"
                "    <Nullable>enable</Nullable>\n"
                "  </PropertyGroup>\n"
                "</Project>\n"
            ),
            "Program.cs": (
                "Console.WriteLine(\"Hello from .NET\");\n"
            ),
        }
        return self._wrap_files(files)

    def _build_dotnet_webapi(self, plan, use_scaffold: bool):
        project_name = plan.get("project_name", "DotnetWebApi")
        if use_scaffold:
            return {
                "scaffold": [["dotnet", "new", "webapi", "-o", project_name]],
                "files": {
                    "README.md": "# ASP.NET Core API\n\nGenerated with dotnet new.\n",
                },
            }

        files = {
            "README.md": "# ASP.NET Core API\n\nMinimal API.\n",
            f"{project_name}.csproj": (
                "<Project Sdk=\"Microsoft.NET.Sdk.Web\">\n"
                "  <PropertyGroup>\n"
                "    <TargetFramework>net8.0</TargetFramework>\n"
                "    <ImplicitUsings>enable</ImplicitUsings>\n"
                "    <Nullable>enable</Nullable>\n"
                "  </PropertyGroup>\n"
                "</Project>\n"
            ),
            "Program.cs": (
                "var builder = WebApplication.CreateBuilder(args);\n"
                "var app = builder.Build();\n\n"
                "app.MapGet(\"/health\", () => new { status = \"ok\" });\n"
                "app.MapGet(\"/hello\", () => \"Hello from ASP.NET Core\");\n\n"
                "app.Run();\n"
            ),
        }
        return self._wrap_files(files)

    def _build_with_llm(self, plan, spec):
        from tools.llm_tool import call_ollama, load_json_from_text

        memory_context = plan.get("memory_context", "")
        memory_text = f"\nRelated history:\n{memory_context}\n" if memory_context else ""
        spec_text = ""
        if isinstance(spec, dict) and spec:
            spec_text = f"\nSPEC JSON:\n{json.dumps(spec, ensure_ascii=True)}\n"
        prompt = (
            "Return JSON only. Keys: response, files (object of path->content), "
            "run_command (array), run_mode (oneshot/server), install_commands (array of arrays). "
            f"User request: {plan.get('user_request', '')}"
            f"{memory_text}"
            f"{spec_text}"
        )
        response = call_ollama(prompt, model=self.llm_model, host=self.llm_host)
        payload = load_json_from_text(response) or {}
        files = payload.get("files") if isinstance(payload.get("files"), dict) else {}

        plan_updates = {}
        if isinstance(payload.get("response"), str):
            plan_updates["response"] = payload.get("response").strip()
        if isinstance(payload.get("run_command"), list):
            plan_updates["run_command"] = payload["run_command"]
        if isinstance(payload.get("run_mode"), str):
            plan_updates["run_mode"] = payload["run_mode"]
        if isinstance(payload.get("install_commands"), list):
            plan_updates["install_commands"] = payload["install_commands"]

        return {
            "files": files,
            "plan_updates": plan_updates,
        }

    def _wrap_files(self, files: dict):
        return {
            "files": files,
        }

    def _build_fastapi(self, serve_frontend: bool):
        files = {
            "README.md": (
                "# FastAPI Project\n\n"
                "Run the server and open the browser to http://127.0.0.1:8000.\n"
            ),
            "requirements.txt": "fastapi\nuvicorn\n",
            "data.json": "[]\n",
            "backend/__init__.py": "",
            "backend/models.py": (
                "from pydantic import BaseModel\n\n"
                "class TodoItem(BaseModel):\n"
                "    id: int\n"
                "    title: str\n"
                "    done: bool = False\n\n"
                "class TodoItemCreate(BaseModel):\n"
                "    title: str\n"
            ),
            "backend/storage.py": (
                "import json\n"
                "from pathlib import Path\n"
                "from typing import List, Dict\n\n"
                "DATA_FILE = Path(__file__).resolve().parent.parent / \"data.json\"\n\n"
                "def load_items() -> List[Dict]:\n"
                "    if not DATA_FILE.exists():\n"
                "        return []\n"
                "    with DATA_FILE.open(\"r\", encoding=\"utf-8\") as handle:\n"
                "        return json.load(handle)\n\n"
                "def save_items(items: List[Dict]) -> None:\n"
                "    with DATA_FILE.open(\"w\", encoding=\"utf-8\") as handle:\n"
                "        json.dump(items, handle, indent=2)\n\n"
                "def next_id(items: List[Dict]) -> int:\n"
                "    return max([item.get(\"id\", 0) for item in items], default=0) + 1\n"
            ),
            "backend/app.py": (
                "from pathlib import Path\n"
                "from typing import List\n"
                "from fastapi import FastAPI, HTTPException\n"
                "from fastapi.staticfiles import StaticFiles\n"
                "from models import TodoItem, TodoItemCreate\n"
                "from storage import load_items, save_items, next_id\n\n"
                "def create_app(serve_frontend: bool = False) -> FastAPI:\n"
                "    app = FastAPI(title=\"Todo API\")\n\n"
                "    @app.get(\"/health\")\n"
                "    def health():\n"
                "        return {\"status\": \"ok\"}\n\n"
                "    @app.get(\"/api/todos\", response_model=List[TodoItem])\n"
                "    def list_todos():\n"
                "        return load_items()\n\n"
                "    @app.post(\"/api/todos\", response_model=TodoItem)\n"
                "    def add_todo(payload: TodoItemCreate):\n"
                "        items = load_items()\n"
                "        item = TodoItem(id=next_id(items), title=payload.title, done=False)\n"
                "        items.append(item.dict())\n"
                "        save_items(items)\n"
                "        return item\n\n"
                "    @app.put(\"/api/todos/{item_id}/done\", response_model=TodoItem)\n"
                "    def mark_done(item_id: int):\n"
                "        items = load_items()\n"
                "        for item in items:\n"
                "            if item[\"id\"] == item_id:\n"
                "                item[\"done\"] = True\n"
                "                save_items(items)\n"
                "                return item\n"
                "        raise HTTPException(status_code=404, detail=\"Todo not found\")\n\n"
                "    @app.delete(\"/api/todos/{item_id}\")\n"
                "    def delete_todo(item_id: int):\n"
                "        items = load_items()\n"
                "        new_items = [item for item in items if item[\"id\"] != item_id]\n"
                "        if len(new_items) == len(items):\n"
                "            raise HTTPException(status_code=404, detail=\"Todo not found\")\n"
                "        save_items(new_items)\n"
                "        return {\"deleted\": item_id}\n\n"
                "    if serve_frontend:\n"
                "        frontend_dir = Path(__file__).resolve().parent.parent / \"frontend\"\n"
                "        app.mount(\"/\", StaticFiles(directory=str(frontend_dir), html=True), name=\"frontend\")\n\n"
                "    return app\n\n"
                f"app = create_app(serve_frontend={str(serve_frontend)})\n"
            ),
            "backend/main.py": (
                "import uvicorn\n"
                "from app import app\n\n"
                "if __name__ == \"__main__\":\n"
                "    uvicorn.run(app, host=\"127.0.0.1\", port=8000)\n"
            ),
        }

        if serve_frontend:
            files["frontend/index.html"] = (
                "<!doctype html>\n"
                "<html>\n"
                "  <head>\n"
                "    <meta charset=\"utf-8\" />\n"
                "    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
                "    <title>Todo App</title>\n"
                "    <style>\n"
                "      body { font-family: Arial, sans-serif; margin: 2rem; }\n"
                "      .row { display: flex; gap: 0.5rem; margin-bottom: 1rem; }\n"
                "      .item { margin: 0.25rem 0; }\n"
                "      .done { text-decoration: line-through; color: #666; }\n"
                "    </style>\n"
                "  </head>\n"
                "  <body>\n"
                "    <div id=\"root\"></div>\n"
                "    <script crossorigin src=\"https://unpkg.com/react@18/umd/react.production.min.js\"></script>\n"
                "    <script crossorigin src=\"https://unpkg.com/react-dom@18/umd/react-dom.production.min.js\"></script>\n"
                "    <script>\n"
                "      const e = React.createElement;\n"
                "      function App() {\n"
                "        const [items, setItems] = React.useState([]);\n"
                "        const [title, setTitle] = React.useState(\"\");\n\n"
                "        async function refresh() {\n"
                "          const res = await fetch('/api/todos');\n"
                "          const data = await res.json();\n"
                "          setItems(data);\n"
                "        }\n\n"
                "        async function addItem() {\n"
                "          if (!title.trim()) return;\n"
                "          await fetch('/api/todos', {\n"
                "            method: 'POST',\n"
                "            headers: { 'Content-Type': 'application/json' },\n"
                "            body: JSON.stringify({ title })\n"
                "          });\n"
                "          setTitle('');\n"
                "          refresh();\n"
                "        }\n\n"
                "        async function markDone(id) {\n"
                "          await fetch(`/api/todos/${id}/done`, { method: 'PUT' });\n"
                "          refresh();\n"
                "        }\n\n"
                "        async function removeItem(id) {\n"
                "          await fetch(`/api/todos/${id}`, { method: 'DELETE' });\n"
                "          refresh();\n"
                "        }\n\n"
                "        React.useEffect(() => { refresh(); }, []);\n\n"
                "        return e('div', null,\n"
                "          e('h1', null, 'Todo App'),\n"
                "          e('div', { className: 'row' },\n"
                "            e('input', {\n"
                "              value: title,\n"
                "              onChange: (ev) => setTitle(ev.target.value),\n"
                "              placeholder: 'New todo'\n"
                "            }),\n"
                "            e('button', { onClick: addItem }, 'Add')\n"
                "          ),\n"
                "          e('div', null,\n"
                "            items.map((item) =>\n"
                "              e('div', { key: item.id, className: 'item' },\n"
                "                e('span', { className: item.done ? 'done' : '' }, `#${item.id}: ${item.title}`),\n"
                "                e('button', { onClick: () => markDone(item.id) }, 'Done'),\n"
                "                e('button', { onClick: () => removeItem(item.id) }, 'Remove')\n"
                "              )\n"
                "            )\n"
                "          )\n"
                "        );\n"
                "      }\n\n"
                "      const root = ReactDOM.createRoot(document.getElementById('root'));\n"
                "      root.render(e(App));\n"
                "    </script>\n"
                "  </body>\n"
                "</html>\n"
            )

        return files