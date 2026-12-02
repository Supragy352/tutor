"""Reference solution for the ESP-IDF from scratch course (Python 3 stdlib only)."""
import re
import sys


def split_blocks(text):
    blocks = []
    cur = []
    for line in text.splitlines():
        if line.strip() == "---":
            blocks.append("\n".join(cur))
            cur = []
        else:
            cur.append(line)
    blocks.append("\n".join(cur))
    return blocks


def non_empty_lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


# ---------- stage 1: toolchain, targets, and idf.py workflow ----------

BOARDS = {
    "esp32c6": {
        "board": "Waveshare ESP32-C6-DEV-KIT-N8",
        "arch": "riscv32",
        "cores": 1,
        "flash_mb": 8,
        "psram_mb": 0,
        "console": "uart_or_usb_serial_jtag",
        "led": "GPIO8(WS2812)",
        "boot": "GPIO9",
    },
    "esp32s3": {
        "board": "Seeed XIAO ESP32-S3",
        "arch": "xtensa",
        "cores": 2,
        "flash_mb": 8,
        "psram_mb": 8,
        "console": "usb_serial_jtag",
        "led": "GPIO21(active_low)",
        "boot": "GPIO0",
    },
}

ESP_ERRORS = {
    0: "ESP_OK",
    -1: "ESP_FAIL",
    0x101: "ESP_ERR_NO_MEM",
    0x102: "ESP_ERR_INVALID_ARG",
    0x103: "ESP_ERR_INVALID_STATE",
    0x104: "ESP_ERR_INVALID_SIZE",
    0x105: "ESP_ERR_NOT_FOUND",
    0x106: "ESP_ERR_NOT_SUPPORTED",
    0x107: "ESP_ERR_TIMEOUT",
}


def cmd_plan(args):
    if args[0] == "err":
        for tok in args[1:]:
            code = int(tok, 0)
            name = ESP_ERRORS.get(code, "ESP_ERR_UNKNOWN")
            print(f"{tok}={name}")
        return

    target, port, mode = args[0], args[1], args[2]
    if target not in BOARDS:
        print(f"ERR unsupported target {target}")
        return
    b = BOARDS[target]
    print(
        f"target={target} arch={b['arch']} cores={b['cores']} "
        f"flash_mb={b['flash_mb']} psram_mb={b['psram_mb']} "
        f"console={b['console']} led={b['led']} boot={b['boot']}"
    )
    if mode == "bootstrap":
        cmds = [
            f"idf.py set-target {target}",
            "idf.py build",
            f"idf.py -p {port} flash monitor",
        ]
    elif mode == "flash":
        cmds = [
            "idf.py build",
            f"idf.py -p {port} flash monitor",
        ]
    elif mode == "switch":
        cmds = [
            "idf.py fullclean",
            f"idf.py set-target {target}",
            "idf.py build",
        ]
    else:
        print(f"ERR unsupported mode {mode}")
        return
    for i, c in enumerate(cmds, 1):
        print(f"{i}. {c}")


# ---------- stage 2: project layout, CMake components, and idf_component_register ----------

BUILTIN_COMPONENTS = {
    "driver",
    "esp_driver_gpio",
    "esp_driver_i2c",
    "esp_driver_spi",
    "esp_timer",
    "esp_wifi",
    "esp_event",
    "esp_netif",
    "esp_http_server",
    "esp_http_client",
    "nvs_flash",
    "freertos",
    "log",
}


def parse_idf_register(text):
    m = re.search(r"idf_component_register\s*\((.*?)\)", text, flags=re.DOTALL)
    if not m:
        return None
    body = m.group(1)
    tokens = re.findall(r'"[^"]*"|\S+', body)
    tokens = [t.strip('"') for t in tokens]
    keywords = {"SRCS", "INCLUDE_DIRS", "REQUIRES", "PRIV_REQUIRES"}
    parsed = {k: [] for k in keywords}
    cur = None
    for tok in tokens:
        if tok in keywords:
            cur = tok
        elif cur is not None:
            parsed[cur].append(tok)
    return parsed


def parse_component_yml(text):
    deps = set()
    in_deps = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if re.match(r"^dependencies\s*:", line):
            in_deps = True
            continue
        if in_deps:
            if not line.startswith((" ", "\t")):
                in_deps = False
                continue
            m = re.match(r"^\s+([A-Za-z0-9_./-]+)\s*:", line)
            if m:
                dep = m.group(1).strip()
                deps.add(dep)
                if "/" in dep:
                    deps.add(dep.split("/", 1)[1])
    return deps


def cmd_cmake(_args):
    blocks = split_blocks(sys.stdin.read())
    files = {}
    for blk in blocks:
        lines = [l for l in blk.splitlines() if l.strip() != ""]
        if not lines:
            continue
        header = lines[0].strip()
        if not header.startswith("FILE "):
            continue
        path = header[5:].strip()
        files[path] = "\n".join(lines[1:])

    errors = []
    project_name = None

    if "CMakeLists.txt" not in files:
        errors.append("missing root CMakeLists.txt")
    else:
        root = files["CMakeLists.txt"]
        inc_m = re.search(r"include\s*\(\s*\$ENV\{IDF_PATH\}/tools/cmake/project\.cmake\s*\)", root)
        proj_m = re.search(r"project\s*\(\s*([A-Za-z0-9_-]+)\s*\)", root)
        if not inc_m:
            errors.append("root CMakeLists.txt missing project.cmake include")
        if not proj_m:
            errors.append("root CMakeLists.txt missing project(<name>)")
        else:
            project_name = proj_m.group(1)
        if inc_m and proj_m and inc_m.start() > proj_m.start():
            errors.append("project() must appear after project.cmake include")

    comp_files = {}
    yml_deps = {}
    for path, content in files.items():
        if path == "main/CMakeLists.txt":
            comp_files["main"] = content
        elif path.startswith("components/") and path.endswith("/CMakeLists.txt"):
            parts = path.split("/")
            if len(parts) == 3:
                comp_files[parts[1]] = content
        elif path == "main/idf_component.yml":
            yml_deps["main"] = parse_component_yml(content)
        elif path.startswith("components/") and path.endswith("/idf_component.yml"):
            parts = path.split("/")
            if len(parts) == 3:
                yml_deps[parts[1]] = parse_component_yml(content)

    if "main" not in comp_files:
        errors.append("missing main/CMakeLists.txt")

    comps = {}
    for name in sorted(comp_files):
        parsed = parse_idf_register(comp_files[name])
        if parsed is None:
            errors.append(f"component {name} missing idf_component_register")
            continue
        if not parsed["SRCS"] and not parsed["INCLUDE_DIRS"]:
            errors.append(f"component {name} has neither SRCS nor INCLUDE_DIRS")
        req = set(parsed["REQUIRES"])
        priv = set(parsed["PRIV_REQUIRES"])
        dup = sorted(req & priv)
        for d in dup:
            errors.append(f"component {name} lists {d} in both REQUIRES and PRIV_REQUIRES")
        comps[name] = parsed

    local_names = set(comps.keys())
    for name in sorted(comps):
        allowed_yml = yml_deps.get(name, set())
        all_deps = comps[name]["REQUIRES"] + comps[name]["PRIV_REQUIRES"]
        for dep in all_deps:
            if dep == name:
                errors.append(f"component {name} cannot depend on itself")
            elif dep not in BUILTIN_COMPONENTS and dep not in local_names and dep not in allowed_yml:
                errors.append(f"component {name} unknown dependency {dep}")

    # Topological sort on local component dependencies (Kahn's algorithm, lex tie-break)
    indeg = {c: 0 for c in comps}
    adj = {c: set() for c in comps}
    for name, parsed in comps.items():
        for dep in set(parsed["REQUIRES"]) | set(parsed["PRIV_REQUIRES"]):
            if dep in comps and dep != name:
                adj[dep].add(name)
                indeg[name] += 1

    order = []
    ready = sorted(c for c, d in indeg.items() if d == 0)
    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
                ready.sort()

    if len(order) != len(comps):
        errors.append("cyclic component dependency detected")

    if errors:
        for e in sorted(set(errors)):
            print(f"ERR {e}")
        return

    print(f"OK project={project_name}")
    for name in order:
        p = comps[name]
        req_s = ",".join(sorted(p["REQUIRES"])) if p["REQUIRES"] else "none"
        priv_s = ",".join(sorted(p["PRIV_REQUIRES"])) if p["PRIV_REQUIRES"] else "none"
        print(f"component {name} srcs={len(p['SRCS'])} req={req_s} priv={priv_s}")


# ---------- stage 3: menuconfig, sdkconfig, and sdkconfig.defaults ----------

def apply_sdkconfig_lines(cfg, text):
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m_unset = re.match(r"^#\s*(CONFIG_[A-Za-z0-9_]+)\s+is\s+not\s+set$", line)
        if m_unset:
            cfg[m_unset.group(1)] = "n"
            continue
        if line.startswith("#"):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()


def cmd_sdkconfig(args):
    target = args[0]
    blocks = split_blocks(sys.stdin.read())
    cfg = {}
    apply_sdkconfig_lines(cfg, blocks[0])
    if len(blocks) > 2:
        apply_sdkconfig_lines(cfg, blocks[1])
        queries = non_empty_lines(blocks[2])
    else:
        queries = non_empty_lines(blocks[1])

    warns = []
    if "CONFIG_FREERTOS_HZ" in cfg:
        hz = int(cfg["CONFIG_FREERTOS_HZ"])
        if hz < 100 or hz > 1000:
            warns.append(f"WARN CONFIG_FREERTOS_HZ={hz} out of range 100..1000")
    if target == "esp32c6" and cfg.get("CONFIG_SPIRAM") == "y":
        warns.append("WARN CONFIG_SPIRAM unsupported on esp32c6")
    if target == "esp32s3" and cfg.get("CONFIG_FREERTOS_UNICORE") == "y":
        warns.append("WARN CONFIG_FREERTOS_UNICORE disables second core on esp32s3")

    for sym in queries:
        val = cfg.get(sym, "unset")
        print(f"{sym}={val}")
    for w in warns:
        print(w)


# ---------- stage 4: structured logging with ESP_LOG ----------

LOG_LEVELS = {
    "NONE": 0,
    "ERROR": 1,
    "WARN": 2,
    "INFO": 3,
    "DEBUG": 4,
    "VERBOSE": 5,
}
LOG_CHAR = {
    "ERROR": "E",
    "WARN": "W",
    "INFO": "I",
    "DEBUG": "D",
    "VERBOSE": "V",
}


def cmd_log(args):
    max_lvl = LOG_LEVELS[args[0]]
    default_lvl = max_lvl
    tag_lvls = {}
    emitted = 0
    dropped = 0
    for line in non_empty_lines(sys.stdin.read()):
        parts = line.split(None, 3)
        cmd = parts[0]
        if cmd == "SET":
            tag, lvl_name = parts[1], parts[2]
            lvl = LOG_LEVELS[lvl_name]
            if tag == "*":
                default_lvl = lvl
                tag_lvls.clear()
            else:
                tag_lvls[tag] = lvl
        elif cmd == "LOG":
            ts, lvl_name, rest = parts[1], parts[2], parts[3]
            tag, msg = rest.split(None, 1)
            lvl = LOG_LEVELS[lvl_name]
            eff = min(tag_lvls.get(tag, default_lvl), max_lvl)
            if lvl <= eff:
                print(f"{LOG_CHAR[lvl_name]} ({ts}) {tag}: {msg}")
                emitted += 1
            else:
                dropped += 1
    print(f"summary emitted={emitted} dropped={dropped}")


# ---------- stage 5: GPIO driver configuration, bitmasks, and board pin rules ----------

GPIO_SPECS = {
    "esp32c6": {
        "max_pin": 30,
        "reserved": set(range(24, 31)),
        "strapping": {4, 5, 8, 9, 15},
    },
    "esp32s3": {
        "max_pin": 48,
        "reserved": set(range(26, 38)),
        "strapping": {0, 3, 45, 46},
    },
}


def cmd_gpio(args):
    target = args[0]
    spec = GPIO_SPECS[target]
    combined = 0
    for line in non_empty_lines(sys.stdin.read()):
        pin_s, mode, pull, intr = line.split()
        pin = int(pin_s)
        if pin < 0 or pin > spec["max_pin"]:
            print(f"ERR pin={pin} reason=out_of_range")
            continue
        if pin in spec["reserved"]:
            print(f"ERR pin={pin} reason=reserved")
            continue
        bit = 1 << pin
        combined |= bit
        suffix = " [strapping]" if pin in spec["strapping"] else ""
        print(f"OK pin={pin} mask=0x{bit:x} flags={mode},{pull},{intr}{suffix}")
    print(f"combined_mask=0x{combined:x}")


# ---------- stage 6: FreeRTOS tasks, priorities, stack sizing, and core affinity ----------

def cmd_rtos(args):
    target = args[0]
    total_ticks = int(args[1])
    num_cores = BOARDS[target]["cores"]
    tasks = []
    for idx, line in enumerate(non_empty_lines(sys.stdin.read())):
        name, prio_s, core_s, work_s, period_s = line.split()
        if core_s != "any":
            c = int(core_s)
            if c < 0 or c >= num_cores:
                print(f"ERR task {name} invalid core {c} for {target}")
                return
            core = c
        else:
            core = None
        tasks.append({
            "idx": idx,
            "name": name,
            "prio": int(prio_s),
            "core": core,
            "work": int(work_s),
            "period": int(period_s),
            "rem": 0,
            "ran": 0,
            "missed": 0,
        })

    timelines = [[] for _ in range(num_cores)]
    idle_counts = [0] * num_cores

    for t in range(total_ticks):
        for tk in tasks:
            if tk["period"] == 0:
                if tk["rem"] == 0:
                    tk["rem"] = tk["work"]
            elif t % tk["period"] == 0:
                if tk["rem"] > 0:
                    tk["missed"] += 1
                else:
                    tk["rem"] = tk["work"]

        chosen_idxs = set()
        for c in range(num_cores):
            candidates = [
                tk for tk in tasks
                if tk["rem"] > 0
                and tk["idx"] not in chosen_idxs
                and (tk["core"] is None or tk["core"] == c)
            ]
            if not candidates:
                timelines[c].append("IDLE")
                idle_counts[c] += 1
            else:
                candidates.sort(key=lambda x: (-x["prio"], x["idx"]))
                pick = candidates[0]
                chosen_idxs.add(pick["idx"])
                pick["rem"] -= 1
                pick["ran"] += 1
                timelines[c].append(pick["name"])

    for c in range(num_cores):
        print(f"core{c}: " + " ".join(timelines[c]))
    for tk in tasks:
        print(f"task {tk['name']} ran={tk['ran']} missed={tk['missed']}")
    twdt = "triggered" if total_ticks >= 10 and any(cnt == 0 for cnt in idle_counts) else "ok"
    print(f"twdt={twdt}")


# ---------- stage 7: FreeRTOS queues and priority-inheritance mutexes ----------

def cmd_sync(args):
    mode = args[0]
    if mode == "queue":
        cap = int(args[1])
        buf = []
        for line in non_empty_lines(sys.stdin.read()):
            parts = line.split()
            op = parts[0]
            if op == "SEND":
                val = int(parts[1])
                if len(buf) < cap:
                    buf.append(val)
                    print("OK")
                else:
                    print("FULL")
            elif op == "OVERWRITE":
                if cap != 1:
                    print("ERR")
                else:
                    buf = [int(parts[1])]
                    print("OK")
            elif op == "RECV":
                if buf:
                    print(f"VAL {buf.pop(0)}")
                else:
                    print("EMPTY")
            elif op == "PEEK":
                if buf:
                    print(f"VAL {buf[0]}")
                else:
                    print("EMPTY")
            elif op == "STAT":
                print(f"waiting={len(buf)} free={cap - len(buf)}")
    elif mode == "mutex":
        base_prio = {}
        eff_prio = {}
        owner = None
        waiters = []
        for line in non_empty_lines(sys.stdin.read()):
            parts = line.split()
            op = parts[0]
            if op == "TASK":
                name, p = parts[1], int(parts[2])
                base_prio[name] = p
                eff_prio[name] = p
            elif op == "LOCK":
                name = parts[1]
                if owner is None:
                    owner = name
                    print("OK")
                else:
                    waiters.append(name)
                    if eff_prio[name] > eff_prio[owner]:
                        eff_prio[owner] = eff_prio[name]
                    print(f"BLOCKED owner={owner} eff_prio={eff_prio[owner]}")
            elif op == "UNLOCK":
                name = parts[1]
                if owner != name:
                    print("ERR not_owner")
                else:
                    eff_prio[name] = base_prio[name]
                    if waiters:
                        best_i = max(range(len(waiters)), key=lambda i: (eff_prio[waiters[i]], -i))
                        nxt = waiters.pop(best_i)
                        owner = nxt
                        if waiters:
                            eff_prio[owner] = max(base_prio[owner], max(eff_prio[w] for w in waiters))
                        else:
                            eff_prio[owner] = base_prio[owner]
                        print(f"GRANTED {owner} eff_prio={eff_prio[owner]}")
                    else:
                        owner = None
                        print("UNLOCKED")


# ---------- stage 8: timers — esp_timer microseconds vs FreeRTOS ticks ----------

def cmd_timer(args):
    op = args[0]
    if op == "ticks":
        hz = int(args[1])
        for line in non_empty_lines(sys.stdin.read()):
            ms = int(line)
            ticks = (ms * hz) // 1000
            actual = (ticks * 1000.0) / hz
            warn = "zero_ticks" if ms > 0 and ticks == 0 else "ok"
            print(f"ms={ms} ticks={ticks} actual_ms={actual:.4f} warn={warn}")
    elif op == "schedule":
        end_us = int(args[1])
        timers = {}
        order = []
        stops = {}
        for idx, line in enumerate(non_empty_lines(sys.stdin.read())):
            parts = line.split()
            kind = parts[0]
            if kind in ("ONCE", "PERIODIC"):
                name, start, interval = parts[1], int(parts[2]), int(parts[3])
                timers[name] = (kind, start, interval, idx)
                order.append(name)
            elif kind == "STOP":
                stops[parts[1]] = int(parts[2])
        events = []
        for name in order:
            kind, start, interval, idx = timers[name]
            limit = min(end_us, stops.get(name, end_us))
            if kind == "ONCE":
                t = start + interval
                if t <= limit:
                    events.append((t, idx, name))
            else:
                t = start + interval
                while t <= limit:
                    events.append((t, idx, name))
                    t += interval
        events.sort()
        for t, _idx, name in events:
            print(f"t={t} fire {name}")


# ---------- stage 9: GPIO interrupts, IRAM_ATTR, and ISR-safe deferred processing ----------

def cmd_isr(args):
    q_cap = int(args[0])
    debounce_us = int(args[1])
    queue = []
    last_accepted = {}
    accepted = 0
    bounced = 0
    dropped = 0
    for line in non_empty_lines(sys.stdin.read()):
        parts = line.split()
        op = parts[0]
        if op == "EDGE":
            ts, pin, lvl = int(parts[1]), int(parts[2]), int(parts[3])
            if len(queue) < q_cap:
                queue.append((ts, pin, lvl))
            else:
                dropped += 1
        elif op == "DRAIN":
            n = int(parts[1])
            for _ in range(min(n, len(queue))):
                ts, pin, lvl = queue.pop(0)
                if pin not in last_accepted or (ts - last_accepted[pin]) >= debounce_us:
                    last_accepted[pin] = ts
                    accepted += 1
                    print(f"ACCEPT ts={ts} pin={pin} level={lvl}")
                else:
                    bounced += 1
    print(f"summary accepted={accepted} bounced={bounced} dropped={dropped} pending={len(queue)}")


# ---------- stage 10: I2C master driver & sensor register frames ----------

def crc8_sht(data):
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x31) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def decode_sht_bytes(raw_bytes):
    if len(raw_bytes) != 6:
        return None
    if crc8_sht(raw_bytes[0:2]) != raw_bytes[2] or crc8_sht(raw_bytes[3:5]) != raw_bytes[5]:
        return None
    raw_t = (raw_bytes[0] << 8) | raw_bytes[1]
    raw_rh = (raw_bytes[3] << 8) | raw_bytes[4]
    temp_c = -45.0 + 175.0 * raw_t / 65535.0
    rh_pct = min(100.0, max(0.0, 100.0 * raw_rh / 65535.0))
    return temp_c, rh_pct


def cmd_i2c(args):
    op = args[0]
    if op == "probe":
        addrs = [int(tok, 0) for tok in sys.stdin.read().split()]
        valid = []
        for a in sorted(set(addrs)):
            if 0x08 <= a <= 0x77:
                valid.append(a)
                print(f"FOUND 0x{a:02x}")
            else:
                print(f"SKIP 0x{a:02x}")
        print(f"total={len(valid)}")
    elif op == "decode-sht":
        for line in non_empty_lines(sys.stdin.read()):
            bs = [int(t, 16) for t in line.split()]
            decoded = decode_sht_bytes(bs)
            if decoded is None:
                print("CRC_ERR")
            else:
                temp_c, rh_pct = decoded
                print(f"temp={temp_c:.2f}C rh={rh_pct:.2f}%")
    elif op == "frame-write":
        for line in non_empty_lines(sys.stdin.read()):
            toks = line.split()
            addr = int(toks[0], 0)
            if not (0x08 <= addr <= 0x77):
                print("ERR invalid_addr")
                continue
            addr_w = (addr << 1) & 0xFF
            payload = [int(t, 0) & 0xFF for t in toks[1:]]
            out = [f"{addr_w:02x}"] + [f"{b:02x}" for b in payload]
            print("START " + " ".join(out) + " STOP")


# ---------- stage 11: SPI master driver, clock modes, and full-duplex framing ----------

def cmd_spi(args):
    op = args[0]
    if op == "mode":
        for line in non_empty_lines(sys.stdin.read()):
            m_s, clk_s = line.split()
            m, clk = int(m_s), int(clk_s)
            if m not in (0, 1, 2, 3):
                print("ERR invalid_mode")
                continue
            cpol = (m >> 1) & 1
            cpha = m & 1
            idle = "HIGH" if cpol else "LOW"
            sample = "RISING" if (cpol == cpha) else "FALLING"
            period_ns = 1_000_000_000 // clk
            print(f"mode={m} cpol={cpol} cpha={cpha} idle={idle} sample={sample} period_ns={period_ns}")
    elif op == "xfer":
        blocks = split_blocks(sys.stdin.read())
        regs = [0] * 128
        for line in non_empty_lines(blocks[0]):
            k, v = line.split("=", 1)
            regs[int(k, 0) & 0x7F] = int(v, 0) & 0xFF
        for line in non_empty_lines(blocks[1]):
            toks = line.split()
            assert toks[0] == "TX"
            tx = [int(t, 16) & 0xFF for t in toks[1:]]
            cmd = tx[0]
            is_read = bool(cmd & 0x80)
            addr = cmd & 0x7F
            rx = [0xFF]
            for i, b in enumerate(tx[1:]):
                r = (addr + i) & 0x7F
                if is_read:
                    rx.append(regs[r])
                else:
                    regs[r] = b
                    rx.append(0x00)
            print("RX " + " ".join(f"{b:02x}" for b in rx))


# ---------- stage 12: partition tables and flash memory layout ----------

def parse_size(s):
    s = s.strip()
    if s.lower().endswith("k"):
        return int(s[:-1], 0) * 1024
    if s.lower().endswith("m"):
        return int(s[:-1], 0) * 1024 * 1024
    return int(s, 0)


def align_up(val, align):
    return ((val + align - 1) // align) * align


def cmd_partition(args):
    flash_bytes = int(args[0]) * 1024 * 1024
    cursor = 0x9000
    parts = []
    seen_names = set()
    errors = []

    for raw in sys.stdin.read().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cols = [c.strip() for c in line.split(",")]
        while len(cols) < 5:
            cols.append("")
        name, ptype, subtype, off_s, size_s = cols[:5]
        if len(name) == 0 or len(name) > 15:
            errors.append(f"invalid name {name}")
            continue
        if name in seen_names:
            errors.append(f"duplicate partition {name}")
        seen_names.add(name)
        size = parse_size(size_s)
        if size <= 0 or size % 0x1000 != 0:
            errors.append(f"partition {name} size must be positive multiple of 4K")
        align = 0x10000 if ptype == "app" else 0x1000
        if off_s:
            offset = parse_size(off_s)
            if offset % align != 0:
                errors.append(f"partition {name} offset 0x{offset:x} not aligned to 0x{align:x}")
        else:
            offset = align_up(cursor, align)
        end = offset + size
        if end > flash_bytes:
            errors.append(f"partition {name} exceeds flash size")
        parts.append((name, ptype, subtype, offset, size, end))
        cursor = max(cursor, end)

    by_off = sorted(parts, key=lambda x: (x[3], x[0]))
    for i in range(1, len(by_off)):
        prev, cur = by_off[i - 1], by_off[i]
        if cur[3] < prev[5]:
            errors.append(f"overlap between {prev[0]} and {cur[0]}")

    if errors:
        for e in sorted(set(errors)):
            print(f"ERR {e}")
        return

    for name, ptype, subtype, off, size, end in parts:
        print(f"{name} {ptype}/{subtype} offset=0x{off:x} size=0x{size:x} end=0x{end:x}")
    max_end = max((p[5] for p in parts), default=0x9000)
    print(f"free_bytes={flash_bytes - max_end}")


# ---------- stage 13: Non-Volatile Storage (NVS) namespaces, keys, and blobs ----------

def cmd_nvs(_args):
    committed = {}  # ns -> {key: (type, val)}
    staged = {}     # ns -> {key: (type, val) or None for delete}

    def current_entry(ns, key):
        if ns in staged and key in staged[ns]:
            return staged[ns][key]
        return committed.get(ns, {}).get(key)

    for line in non_empty_lines(sys.stdin.read()):
        parts = line.split(None, 4)
        op = parts[0]
        if op == "SET":
            ns, key, vtype, raw_val = parts[1], parts[2], parts[3], parts[4]
            if not (1 <= len(ns) <= 15) or not (1 <= len(key) <= 15):
                print("ERR ESP_ERR_NVS_KEY_TOO_LONG")
                continue
            if vtype == "i32":
                v = int(raw_val)
                if not (-(1 << 31) <= v <= (1 << 31) - 1):
                    print("ERR ESP_ERR_INVALID_ARG")
                    continue
                val = str(v)
            elif vtype == "u32":
                v = int(raw_val)
                if not (0 <= v <= (1 << 32) - 1):
                    print("ERR ESP_ERR_INVALID_ARG")
                    continue
                val = str(v)
            elif vtype == "str":
                val = raw_val
            elif vtype == "blob":
                raw_hex = raw_val.lower()
                if len(raw_hex) % 2 != 0 or not re.fullmatch(r"[0-9a-f]+", raw_hex):
                    print("ERR ESP_ERR_INVALID_ARG")
                    continue
                val = raw_hex
            else:
                print("ERR ESP_ERR_INVALID_ARG")
                continue
            staged.setdefault(ns, {})[key] = (vtype, val)
            print("OK")
        elif op == "GET":
            ns, key, vtype = parts[1], parts[2], parts[3]
            ent = current_entry(ns, key)
            if ent is None:
                print("ERR ESP_ERR_NVS_NOT_FOUND")
            elif ent[0] != vtype:
                print("ERR ESP_ERR_NVS_TYPE_MISMATCH")
            else:
                print(f"VAL {ent[1]}")
        elif op == "ERASE":
            ns, key = parts[1], parts[2]
            if current_entry(ns, key) is None:
                print("ERR ESP_ERR_NVS_NOT_FOUND")
            else:
                staged.setdefault(ns, {})[key] = None
                print("OK")
        elif op == "COMMIT":
            ns = parts[1]
            if ns in staged:
                target = committed.setdefault(ns, {})
                for k, v in staged.pop(ns).items():
                    if v is None:
                        target.pop(k, None)
                    else:
                        target[k] = v
                if not target:
                    committed.pop(ns, None)
            print("OK")
        elif op == "REBOOT":
            staged.clear()
            print("REBOOTED")
        elif op == "STATS":
            n_ns = len(committed)
            n_comm = sum(len(d) for d in committed.values())
            n_dirty = sum(len(d) for d in staged.values())
            print(f"namespaces={n_ns} committed_keys={n_comm} dirty_keys={n_dirty}")


# ---------- stage 14: Wi-Fi station and the esp_event state machine ----------

def cmd_wifi(args):
    max_retries = int(args[0])
    base_ms = int(args[1])
    max_ms = int(args[2])
    retries = 0
    for line in non_empty_lines(sys.stdin.read()):
        parts = line.split()
        ev = parts[0]
        if ev == "WIFI_EVENT_STA_START":
            print("ACTION connect")
        elif ev == "WIFI_EVENT_STA_CONNECTED":
            retries = 0
            print("STATE WAIT_IP")
        elif ev == "IP_EVENT_STA_GOT_IP":
            retries = 0
            print(f"CONNECTED ip={parts[1]} bits=CONNECTED")
        elif ev == "WIFI_EVENT_STA_DISCONNECTED":
            reason = parts[1]
            if retries < max_retries:
                delay = min(max_ms, base_ms * (1 << retries))
                retries += 1
                print(f"RETRY attempt={retries}/{max_retries} backoff_ms={delay} reason={reason}")
            else:
                print(f"FAILED reason={reason} bits=FAIL")
        elif ev == "RECONNECT":
            retries = 0
            print("ACTION connect")


# ---------- stage 15: HTTP server (esp_http_server) routing and framing ----------

def parse_query(qs):
    out = {}
    if not qs:
        return out
    for part in qs.split("&"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = v
    return out


def cmd_httpd(_args):
    raw = sys.stdin.read().replace("\r\n", "\n")
    if "\n\n" in raw:
        head, body = raw.split("\n\n", 1)
    else:
        head, body = raw, ""
    lines = head.split("\n")
    req_parts = lines[0].strip().split()
    method, target = req_parts[0], req_parts[1]
    headers = {}
    for hline in lines[1:]:
        if ":" in hline:
            k, v = hline.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    if "?" in target:
        path, qs = target.split("?", 1)
    else:
        path, qs = target, ""
    query = parse_query(qs)

    routes = {
        "/health": {"GET"},
        "/api/info": {"GET"},
        "/api/echo": {"GET"},
        "/api/config": {"POST"},
    }

    if path not in routes:
        status, resp = "404 Not Found", '{"error":"not found"}'
    elif method not in routes[path]:
        status, resp = "405 Method Not Allowed", '{"error":"method not allowed"}'
    elif path == "/health":
        status, resp = "200 OK", '{"status":"ok"}'
    elif path == "/api/info":
        status, resp = "200 OK", '{"fw":"espidf-tutor","targets":["esp32c6","esp32s3"]}'
    elif path == "/api/echo":
        if "msg" not in query or query["msg"] == "":
            status, resp = "400 Bad Request", '{"error":"missing msg"}'
        else:
            status, resp = "200 OK", f'{{"msg":"{query["msg"]}"}}'
    elif path == "/api/config":
        cl = headers.get("content-length")
        body_bytes = body.encode("utf-8")
        if cl is None or int(cl) != len(body_bytes) or "=" not in body:
            status, resp = "400 Bad Request", '{"error":"invalid body"}'
        else:
            k, v = body.split("=", 1)
            k, v = k.strip(), v.strip()
            if not k or not v:
                status, resp = "400 Bad Request", '{"error":"invalid body"}'
            else:
                status, resp = "200 OK", f'{{"updated":"{k}","value":"{v}"}}'

    print(f"HTTP/1.1 {status}")
    print("Content-Type: application/json")
    print(f"Content-Length: {len(resp.encode('utf-8'))}")
    print()
    print(resp)


# ---------- stage 16: HTTP client (esp_http_client) & telemetry payload builder ----------

def cmd_httpc(args):
    op = args[0]
    raw = sys.stdin.read().replace("\r\n", "\n")
    if op == "build-post":
        lines = [l for l in raw.splitlines() if l.strip()]
        url = lines[0].strip()
        body = lines[1].strip()
        m = re.match(r"^https?://([^/]+)(/.*)?$", url)
        host_port = m.group(1)
        path = m.group(2) or "/"
        if host_port.endswith(":80") and url.startswith("http://"):
            host_port = host_port[:-3]
        elif host_port.endswith(":443") and url.startswith("https://"):
            host_port = host_port[:-4]
        print(f"POST {path} HTTP/1.1")
        print(f"Host: {host_port}")
        print("Content-Type: application/json")
        print(f"Content-Length: {len(body.encode('utf-8'))}")
        print()
        print(body)
    elif op == "parse-resp":
        if "\n\n" in raw:
            head, body = raw.split("\n\n", 1)
        else:
            head, body = raw, ""
        lines = head.split("\n")
        code = int(lines[0].split()[1])
        headers = {}
        for hline in lines[1:]:
            if ":" in hline:
                k, v = hline.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        ct = headers.get("content-type", "none").split(";", 1)[0].strip().lower()
        if 200 <= code <= 299:
            cls = "SUCCESS"
        elif code == 429 or 500 <= code <= 599:
            cls = "RETRY"
        else:
            cls = "FATAL"
        body_clean = body.rstrip("\n")
        print(f"status={code} class={cls} content_type={ct} body_bytes={len(body_clean.encode('utf-8'))}")


# ---------- stage 17: memory diagnostics, heap caps, and stack high-water triage ----------

def cmd_diag(args):
    target = args[0]
    severity_rank = {"OK": 0, "WARN": 1, "CRIT": 2}
    overall = "OK"

    def bump(s):
        nonlocal overall
        if severity_rank[s] > severity_rank[overall]:
            overall = s

    for line in non_empty_lines(sys.stdin.read()):
        parts = line.split()
        kind = parts[0]
        if kind == "HEAP":
            cap, free_b, largest_b = parts[1], int(parts[2]), int(parts[3])
            if target == "esp32c6" and cap == "SPIRAM":
                print("ERR SPIRAM invalid on esp32c6")
                bump("CRIT")
                continue
            frag = 0.0 if free_b == 0 else (1.0 - largest_b / free_b) * 100.0
            if free_b < 16384 or largest_b < 8192:
                st = "CRIT"
            elif frag >= 50.0:
                st = "WARN"
            else:
                st = "OK"
            bump(st)
            print(f"HEAP {cap} free={free_b} largest={largest_b} frag={frag:.2f}% status={st}")
        elif kind == "STACK":
            name, alloc, hw = parts[1], int(parts[2]), int(parts[3])
            used = alloc - hw
            pct = (used / alloc) * 100.0
            if hw < 512:
                st = "CRIT"
            elif pct >= 80.0:
                st = "WARN"
            else:
                st = "OK"
            bump(st)
            print(f"STACK {name} used={used}/{alloc} ({pct:.2f}%) free={hw} status={st}")
    print(f"overall={overall}")


# ---------- stage 18: capstone — I2C sensor logger with NVS ring buffer & HTTP API ----------

def cmd_capstone(args):
    cap = int(args[0])
    committed_ring = [None] * cap
    committed_head = 0
    committed_count = 0

    ring = [None] * cap
    head = 0
    count = 0

    def ordered_readings():
        if count == 0:
            return []
        start = (head - count) % cap
        return [ring[(start + i) % cap] for i in range(count)]

    def fmt_reading(r):
        ts, tc, rh = r
        return f'{{"ts":{ts},"temp_c":{tc:.2f},"rh_pct":{rh:.2f}}}'

    for line in non_empty_lines(sys.stdin.read()):
        parts = line.split()
        op = parts[0]
        if op == "SAMPLE":
            ts = int(parts[1])
            bs = [int(t, 16) for t in parts[2:]]
            decoded = decode_sht_bytes(bs)
            if decoded is None:
                print(f"E ({ts}) sensor: i2c crc error")
            else:
                tc, rh = decoded
                slot = head
                ring[slot] = (ts, tc, rh)
                head = (head + 1) % cap
                count = min(count + 1, cap)
                print(f"I ({ts}) sensor: stored temp={tc:.2f}C rh={rh:.2f}% slot={slot}")
        elif op == "COMMIT":
            ts = int(parts[1])
            committed_ring = list(ring)
            committed_head = head
            committed_count = count
            print(f"I ({ts}) nvs: committed count={count}")
        elif op == "REBOOT":
            ts = int(parts[1])
            ring = list(committed_ring)
            head = committed_head
            count = committed_count
            print(f"W ({ts}) sys: rebooted restored={count}")
        elif op == "HTTP":
            method, path = parts[1], parts[2]
            routes = {
                "/api/latest": {"GET"},
                "/api/history": {"GET", "DELETE"},
                "/api/stats": {"GET"},
            }
            if path not in routes:
                print('HTTP 404 {"error":"not found"}')
            elif method not in routes[path]:
                print('HTTP 405 {"error":"method not allowed"}')
            elif path == "/api/latest":
                if count == 0:
                    print('HTTP 404 {"error":"no readings"}')
                else:
                    latest = ring[(head - 1) % cap]
                    print(f"HTTP 200 {fmt_reading(latest)}")
            elif path == "/api/history" and method == "GET":
                items = ",".join(fmt_reading(r) for r in ordered_readings())
                print(f'HTTP 200 {{"count":{count},"readings":[{items}]}}')
            elif path == "/api/history" and method == "DELETE":
                ring = [None] * cap
                head = 0
                count = 0
                print('HTTP 200 {"cleared":true}')
            elif path == "/api/stats":
                if count == 0:
                    print('HTTP 404 {"error":"no readings"}')
                else:
                    temps = [r[1] for r in ordered_readings()]
                    mn, mx, avg = min(temps), max(temps), sum(temps) / len(temps)
                    print(
                        f'HTTP 200 {{"count":{count},"min_temp_c":{mn:.2f},'
                        f'"max_temp_c":{mx:.2f},"avg_temp_c":{avg:.2f}}}'
                    )


COMMANDS = {
    "plan": cmd_plan,
    "cmake": cmd_cmake,
    "sdkconfig": cmd_sdkconfig,
    "log": cmd_log,
    "gpio": cmd_gpio,
    "rtos": cmd_rtos,
    "sync": cmd_sync,
    "timer": cmd_timer,
    "isr": cmd_isr,
    "i2c": cmd_i2c,
    "spi": cmd_spi,
    "partition": cmd_partition,
    "nvs": cmd_nvs,
    "wifi": cmd_wifi,
    "httpd": cmd_httpd,
    "httpc": cmd_httpc,
    "diag": cmd_diag,
    "capstone": cmd_capstone,
}


if __name__ == "__main__":
    COMMANDS[sys.argv[1]](sys.argv[2:])
