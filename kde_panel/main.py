#!/usr/bin/env python3
"""
kde-panel - Administrer KDE Plasma panel widgets fra kommandolinjen
"""
import subprocess
import sys
import os

# Global debug flag - sættes via --debug argument
DEBUG = False

def run_plasma_script(script):
    """Kør et JavaScript script i Plasma"""
    if DEBUG:
        print(f"DEBUG: Kører script:\n{script}", file=sys.stderr)
    
    result = subprocess.run(
        ['qdbus', 'org.kde.plasmashell', '/PlasmaShell', 
         'org.kde.PlasmaShell.evaluateScript', script],
        capture_output=True,
        text=True
    )
    
    if DEBUG:
        print(f"DEBUG: returncode={result.returncode}", file=sys.stderr)
        print(f"DEBUG: stdout={result.stdout}", file=sys.stderr)
        print(f"DEBUG: stderr={result.stderr}", file=sys.stderr)
    
    if result.returncode != 0:
        if result.stderr:
            print(f"Fejl: {result.stderr}", file=sys.stderr)
        else:
            print(f"Fejl: Kommando fejlede (returncode {result.returncode})", file=sys.stderr)
            print(f"Output: {result.stdout}", file=sys.stderr)
        return None
    return result.stdout.strip()

def list_widgets():
    """List alle widgets i alle paneler med position"""
    import re
    
    config_path = os.path.expanduser("~/.config/plasma-org.kde.plasma.desktop-appletsrc")
    
    # Read AppletOrder for all panels
    orders = {}
    try:
        with open(config_path, 'r') as f:
            content = f.read()
        for match in re.finditer(r'\[Containments\]\[(\d+)\]\[General\]\nAppletOrder=([^\n]+)', content):
            orders[match.group(1)] = match.group(2).split(';')
    except:
        pass
    
    script = """
    var result = "";
    panelIds.forEach(function(panelId) {
        var panel = panelById(panelId);
        result += "PANEL:" + panelId + "\\n";
        panel.widgetIds.forEach(function(id) {
            var w = panel.widgetById(id);
            var type = w ? w.type : "<tom>";
            result += "WIDGET:" + id + ":" + type + "\\n";
        });
    });
    print(result);
    """
    output = run_plasma_script(script)
    if output:
        current_panel = None
        for line in output.split('\n'):
            if line.startswith('PANEL:'):
                current_panel = line.split(':')[1]
                print(f"Panel {current_panel}:")
            elif line.startswith('WIDGET:'):
                parts = line.split(':', 2)
                wid = parts[1]
                wtype = parts[2]
                # Find position in AppletOrder
                pos = ""
                if current_panel in orders and wid in orders[current_panel]:
                    pos = f" (pos {orders[current_panel].index(wid)})"
                print(f"  [{wid}] {wtype}{pos}")
        print()

def add_widget(widget_name, panel_id=0, index=None):
    """Tilføj en widget til panelet"""
    index_line = f"w.index = {index};" if index is not None else ""
    script = f"""
    var panel = panelById({panel_id});
    if (!panel) {{
        print("ERROR: Panel {panel_id} ikke fundet");
    }} else {{
        var w = panel.addWidget('{widget_name}');
        {index_line}
        print("OK");
    }}
    """
    result = run_plasma_script(script)
    if result and "OK" in result:
        pos = f" at index {index}" if index is not None else ""
        print(f"✓ Tilføjede {widget_name} til panel {panel_id}{pos}")
    elif result:
        print(result, file=sys.stderr)

def remove_widget(widget_id, panel_id=0):
    """Fjern en widget fra panelet"""
    script = f"""
    var panel = panelById({panel_id});
    if (!panel) {{
        print("ERROR: Panel {panel_id} ikke fundet");
    }} else {{
        var widget = panel.widgetById({widget_id});
        if (widget) {{
            widget.remove();
            print("OK");
        }} else {{
            print("ERROR: Widget {widget_id} ikke fundet i panel {panel_id}");
        }}
    }}
    """
    result = run_plasma_script(script)
    if result and "OK" in result:
        print(f"✓ Fjernede widget {widget_id} fra panel {panel_id}")
    elif result:
        print(result, file=sys.stderr)

def get_widget_info(widget_name, base_path):
    """Hent widget information fra metadata"""
    import json
    from pathlib import Path
    
    widget_path = Path(base_path) / widget_name
    
    # Prøv først metadata.json (Plasma 6)
    json_file = widget_path / "metadata.json"
    if json_file.exists():
        try:
            with open(json_file) as f:
                data = json.load(f)
                plugin = data.get('KPlugin', {})
                form_factors = data.get('X-Plasma-FormFactors', 'tablet,handset,desktop,mediacenter')
                return {
                    'name': plugin.get('Name', widget_name),
                    'description': plugin.get('Description', ''),
                    'category': plugin.get('Category', ''),
                    'form_factors': form_factors
                }
        except:
            pass
    
    # Prøv metadata.desktop (Plasma 5)
    desktop_file = widget_path / "metadata.desktop"
    if desktop_file.exists():
        try:
            with open(desktop_file) as f:
                content = f.read()
                name = ''
                description = ''
                category = ''
                form_factors = ''
                for line in content.split('\n'):
                    if line.startswith('Name='):
                        name = line.split('=', 1)[1].strip()
                    elif line.startswith('Comment='):
                        description = line.split('=', 1)[1].strip()
                    elif line.startswith('X-KDE-PluginInfo-Category='):
                        category = line.split('=', 1)[1].strip()
                    elif line.startswith('X-Plasma-FormFactors='):
                        form_factors = line.split('=', 1)[1].strip()
                return {
                    'name': name or widget_name,
                    'description': description,
                    'category': category,
                    'form_factors': form_factors or 'tablet,handset,desktop,mediacenter'
                }
        except:
            pass
    
    return {'name': widget_name, 'description': '', 'category': '', 'form_factors': 'tablet,handset,desktop,mediacenter'}

def list_available(filter_panel=False):
    """List tilgængelige widget-typer"""
    from pathlib import Path
    
    print("=== Tilgængelige Widgets ===")
    if filter_panel:
        print("(Kun panel-kompatible widgets)")
    
    def can_use_in_panel(form_factors):
        """Tjek om widget kan bruges i panel"""
        if not form_factors:
            return True  # Default: kan bruges overalt
        if isinstance(form_factors, list):
            factors = form_factors
        else:
            factors = [f.strip() for f in form_factors.split(',')]
        return any(f in factors for f in ['horizontal', 'vertical', 'mediacenter', 'tablet', 'handset', 'desktop'])
    
    # Lokale widgets
    local_path = Path.home() / '.local/share/plasma/plasmoids'
    if local_path.exists():
        local_widgets = [d.name for d in local_path.iterdir() if d.is_dir()]
        if local_widgets:
            print("\n--- Lokale widgets ---")
            for widget in sorted(local_widgets):
                info = get_widget_info(widget, local_path)
                
                # Skip hvis vi filtrerer og widget ikke kan bruges i panel
                if filter_panel and not can_use_in_panel(info.get('form_factors', '')):
                    continue
                
                desc = f" - {info['description']}" if info['description'] else ""
                print(f"  {widget}{desc}")
    
    # Globale widgets
    global_path = Path('/usr/share/plasma/plasmoids')
    if global_path.exists():
        global_widgets = [d.name for d in global_path.iterdir() if d.is_dir()]
        if global_widgets:
            print("\n--- System widgets ---")
            for widget in sorted(global_widgets):
                info = get_widget_info(widget, global_path)
                
                # Skip hvis vi filtrerer og widget ikke kan bruges i panel
                if filter_panel and not can_use_in_panel(info.get('form_factors', '')):
                    continue
                
                desc = f" - {info['description']}" if info['description'] else ""
                cat = f" [{info['category']}]" if info['category'] else ""
                print(f"  {widget}{desc}{cat}")

def search_widgets(query, page=1, page_size=20, show_all=False):
    """Søg efter widgets på KDE Store"""
    import urllib.request
    import urllib.parse
    import json
    
    # KDE Store API endpoint
    encoded_query = urllib.parse.quote(query)
    
    # Kategori 418 = Plasma 5 Applets
    # Kategori 706 = Plasma 6 Applets  
    base_url = f"https://api.kde-look.org/ocs/v1/content/data?search={encoded_query}&categories=418,706&type=1"
    print(f"Søger efter '{query}' på KDE Store...")
    
    # Hvis show_all, hent alle resultater
    if show_all:
        print("Henter ALLE sider...")
        all_items = []
        current_page = 1
        
        while True:
            url = f"{base_url}&page={current_page}&pagesize={page_size}"
            
            if DEBUG:
                print(f"DEBUG: Fetching page {current_page}: {url}", file=sys.stderr)
            
            try:
                req = urllib.request.Request(url)
                req.add_header('User-Agent', 'kde-panel/0.1')
                
                with urllib.request.urlopen(req, timeout=10) as response:
                    data = response.read().decode('utf-8')
                    
                    if DEBUG:
                        print(f"\n{'='*80}", file=sys.stderr)
                        print(f"DEBUG: XML Response for page {current_page}:", file=sys.stderr)
                        print(f"{'='*80}", file=sys.stderr)
                        print(data, file=sys.stderr)
                        print(f"{'='*80}\n", file=sys.stderr)
                    
                    import xml.etree.ElementTree as ET
                    root = ET.fromstring(data)
                    
                    items = root.findall('.//data/content')
                    
                    if not items:
                        break
                    
                    all_items.extend(items)
                    
                    # Tjek om der er flere sider
                    meta = root.find('.//meta')
                    if meta is not None:
                        total = meta.find('totalitems')
                        if total is not None:
                            total_items = int(total.text)
                            if len(all_items) >= total_items:
                                break
                    
                    current_page += 1
                    
                    # Sikkerhedsgrænse
                    if current_page > 10:
                        print("(Stoppede ved side 10 - brug --page for at fortsætte manuelt)")
                        break
                        
            except Exception as e:
                print(f"Fejl ved hentning af side {current_page}: {e}", file=sys.stderr)
                break
        
        print(f"\n=== Fandt {len(all_items)} widgets i alt ===\n")
        items_to_show = all_items
        
    else:
        # Normal single-page søgning
        url = f"{base_url}&page={page}&pagesize={page_size}"
        print(f"(side {page})")
        
        if DEBUG:
            print(f"DEBUG: URL = {url}", file=sys.stderr)
    
        try:
            req = urllib.request.Request(url)
            req.add_header('User-Agent', 'kde-panel/0.1')
            
            with urllib.request.urlopen(req, timeout=10) as response:
                data = response.read().decode('utf-8')
                
                if DEBUG:
                    print(f"\n{'='*80}", file=sys.stderr)
                    print(f"DEBUG: XML Response:", file=sys.stderr)
                    print(f"{'='*80}", file=sys.stderr)
                    print(data, file=sys.stderr)
                    print(f"{'='*80}\n", file=sys.stderr)
                
                # Parse XML response (KDE Store bruger OCS XML format)
                import xml.etree.ElementTree as ET
                root = ET.fromstring(data)
                
                # Get total items
                meta = root.find('.//meta')
                total_items = 0
                if meta is not None:
                    total = meta.find('totalitems')
                    if total is not None:
                        total_items = int(total.text)
                
                items = root.findall('.//data/content')
                
                if DEBUG:
                    print(f"DEBUG: Found {len(items)} items in XML", file=sys.stderr)
                    if items:
                        print(f"DEBUG: First item tags: {[child.tag for child in items[0]]}", file=sys.stderr)
                
                if not items:
                    print("Ingen resultater fundet")
                    return
                
                print(f"\n=== Fandt {len(items)} widgets (total: {total_items}) ===\n")
                items_to_show = items
                
        except Exception as e:
            import traceback
            print(f"Fejl ved søgning: {e}", file=sys.stderr)
            if DEBUG:
                traceback.print_exc()
            print("\nTip: Prøv at søge direkte på https://store.kde.org", file=sys.stderr)
            return
    
    # Vis resultater (fælles for begge modes)
    for idx, item in enumerate(items_to_show):
        if DEBUG:
            print(f"\n=== DEBUG: Item {idx} ===", file=sys.stderr)
            print(f"All tags: {[child.tag for child in item]}", file=sys.stderr)
            for child in item:
                text = child.text[:50] if child.text and len(child.text) > 50 else child.text
                print(f"  {child.tag}: {text}", file=sys.stderr)
            
            # Debug find() results
            name_elem = item.find('name')
            downloads_elem = item.find('downloads')
            score_elem = item.find('score')
            print(f"DEBUG find(): name={name_elem}, downloads={downloads_elem}, score={score_elem}", file=sys.stderr)
            if name_elem is not None:
                print(f"DEBUG name.text={repr(name_elem.text)}", file=sys.stderr)
        
        # Try different possible tag names
        name = item.find('name')
        if name is None:
            name = item.find('title')
        
        description = item.find('description')
        if description is None:
            description = item.find('summary')
        
        downloads = item.find('downloads')
        if downloads is None:
            downloads = item.find('downloadcount')
        
        score = item.find('score')
        if score is None:
            score = item.find('rating')
        
        detailpage = item.find('detailpage')
        if detailpage is None:
            detailpage = item.find('link')
        
        name_text = name.text if name is not None else "?"
        desc_text = description.text if description is not None else ""
        downloads_text = downloads.text if downloads is not None else "0"
        score_text = score.text if score is not None else "0"
        url_text = detailpage.text if detailpage is not None else ""
        
        if DEBUG:
            print(f"Extracted: name={name_text}, downloads={downloads_text}, score={score_text}", file=sys.stderr)
        
        # Strip HTML tags fra beskrivelse
        if desc_text:
            import re
            desc_text = re.sub('<[^<]+?>', '', desc_text)
            desc_text = desc_text.strip()
            if len(desc_text) > 100:
                desc_text = desc_text[:97] + "..."
        
        print(f"📦 {name_text}")
        if desc_text:
            print(f"   {desc_text}")
        print(f"   ⬇️  {downloads_text} downloads | ⭐ {score_text}%")
        if url_text:
            print(f"   🔗 {url_text}")
        print()
    
    # Vis pagination info kun hvis ikke show_all
    if not show_all:
        if 'total_items' in locals():
            total_pages = (total_items + page_size - 1) // page_size
            if total_pages > 1:
                print(f"--- Side {page} af {total_pages} ---")
                if page < total_pages:
                    print(f"Næste side: kde-panel search \"{query}\" --page {page + 1}")
                print(f"Alle sider: kde-panel search \"{query}\" --all")

def list_panels():
    """List alle panel IDs"""
    script = """
    var result = "Paneler:\\n";
    panelIds.forEach(function(id) {
        var panel = panelById(id);
        result += "  Panel " + id + " (widgets: " + panel.widgetIds.length + ")\\n";
    });
    print(result);
    """
    output = run_plasma_script(script)
    if output:
        print(output)

def show_widget_info(widget_name):
    """Vis detaljeret information om en widget"""
    from pathlib import Path
    
    # Tjek lokale widgets
    local_path = Path.home() / '.local/share/plasma/plasmoids' / widget_name
    global_path = Path('/usr/share/plasma/plasmoids') / widget_name
    
    if local_path.exists():
        info = get_widget_info(widget_name, local_path.parent)
        location = "Lokal"
        path = local_path
    elif global_path.exists():
        info = get_widget_info(widget_name, global_path.parent)
        location = "System"
        path = global_path
    else:
        print(f"Widget '{widget_name}' ikke fundet", file=sys.stderr)
        return
    
    print(f"=== Widget Info: {widget_name} ===")
    print(f"Navn: {info['name']}")
    print(f"Beskrivelse: {info['description'] or '(ingen)'}")
    print(f"Kategori: {info['category'] or '(ingen)'}")
    print(f"Placering: {location}")
    print(f"Sti: {path}")
    
    # Vis form factors
    form_factors = info.get('form_factors', '')
    if form_factors:
        print(f"\nForm Factors: {form_factors}")
        
        # Forklar hvad de betyder
        if isinstance(form_factors, list):
            factors = form_factors
        else:
            factors = [f.strip() for f in form_factors.split(',')]
        can_use = []
        if 'planar' in factors or 'desktop' in factors:
            can_use.append("Skrivebord")
        if 'horizontal' in factors or 'vertical' in factors or 'mediacenter' in factors:
            can_use.append("Panel")
        if 'tablet' in factors or 'handset' in factors:
            can_use.append("Mobil/Tablet")
        
        if can_use:
            print(f"Kan bruges i: {', '.join(can_use)}")
        else:
            print("Kan bruges i: Alle steder")

def move_widget(widget_id, position, panel_id=2):
    """Flyt en widget til en ny position i panelet via AppletOrder"""
    import re
    
    config_path = os.path.expanduser("~/.config/plasma-org.kde.plasma.desktop-appletsrc")
    
    with open(config_path, 'r') as f:
        content = f.read()
    
    # Find the AppletOrder for this panel
    pattern = rf'(\[Containments\]\[{panel_id}\]\[General\]\n)AppletOrder=([^\n]+)'
    match = re.search(pattern, content)
    
    if not match:
        print(f"Fejl: Ingen AppletOrder fundet for panel {panel_id}", file=sys.stderr)
        return
    
    order = match.group(2).split(';')
    order = [x for x in order if x]  # Remove empty strings
    
    widget_str = str(widget_id)
    
    if widget_str not in order:
        print(f"Fejl: Widget {widget_id} ikke fundet i AppletOrder", file=sys.stderr)
        return
    
    # Remove from current position
    order.remove(widget_str)
    
    # Insert at new position
    if position >= len(order):
        order.append(widget_str)
    else:
        order.insert(position, widget_str)
    
    new_order = ';'.join(order)
    new_content = re.sub(pattern, rf'\1AppletOrder={new_order}', content)
    
    with open(config_path, 'w') as f:
        f.write(new_content)
    
    print(f"✓ Flyttede widget {widget_id} til position {position}")
    print(f"  Ny rækkefølge: {new_order}")
    print(f"  Genstart panel: kquitapp5 plasmashell && plasmashell &")
    
    # Try to refresh without restart
    result = subprocess.run(
        ['qdbus', 'org.kde.plasmashell', '/PlasmaShell',
         'org.kde.PlasmaShell.refreshCurrentShell'],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print("  ✓ Panel genindlæst")
    else:
        print("  ⚠ Kunne ikke genindlæse - genstart plasmashell manuelt")

def config_widget(widget_id, panel_id=2, key=None, value=None, group="General"):
    """Read or write widget configuration"""
    if key is None:
        # Can't enumerate keys via Plasma scripting API
        # Try common keys instead
        common_keys = ['command', 'interval', 'waitForCompletion', 'showBackground',
                       'fontSize', 'bold', 'useFixedFont', 'text', 'value',
                       'icon', 'url', 'label', 'title']
        script_parts = []
        for k in common_keys:
            script_parts.append(f'var v_{k} = w.readConfig("{k}", "<<UNSET>>");')
            script_parts.append(f'if (v_{k} !== "<<UNSET>>") result += "{k}=" + v_{k} + "\\n";')
        
        reads = "\n        ".join(script_parts)
        script = f"""
        var panel = panelById({panel_id});
        if (!panel) {{
            print("ERROR: Panel {panel_id} ikke fundet");
        }} else {{
            var w = panel.widgetById({widget_id});
            if (!w) {{
                print("ERROR: Widget {widget_id} ikke fundet");
            }} else {{
                w.currentConfigGroup = ["{group}"];
                var result = "";
                {reads}
                if (result === "") {{
                    result = "(ingen konfiguration fundet - prøv kde-panel config {widget_id} <key>)";
                }}
                print(result);
            }}
        }}
        """
        output = run_plasma_script(script)
        if output:
            print(output)
    elif value is None:
        # Read single key
        script = f"""
        var panel = panelById({panel_id});
        if (!panel) {{
            print("ERROR: Panel {panel_id} ikke fundet");
        }} else {{
            var w = panel.widgetById({widget_id});
            if (!w) {{
                print("ERROR: Widget {widget_id} ikke fundet");
            }} else {{
                w.currentConfigGroup = ["{group}"];
                print(w.readConfig("{key}"));
            }}
        }}
        """
        output = run_plasma_script(script)
        if output:
            print(output)
    else:
        # Write key=value
        script = f"""
        var panel = panelById({panel_id});
        if (!panel) {{
            print("ERROR: Panel {panel_id} ikke fundet");
        }} else {{
            var w = panel.widgetById({widget_id});
            if (!w) {{
                print("ERROR: Widget {widget_id} ikke fundet");
            }} else {{
                w.currentConfigGroup = ["{group}"];
                w.writeConfig("{key}", "{value}");
                w.reloadConfig();
                print("OK: {key}={value}");
            }}
        }}
        """
        result = run_plasma_script(script)
        if result and "OK" in result:
            print(f"✓ {result}")
        elif result:
            print(result, file=sys.stderr)

def show_help():
    """Vis hjælp"""
    print("Brug: kde-panel <kommando> [argumenter]")
    print()
    print("Kommandoer:")
    print("  list                        List alle widgets i paneler")
    print("  panels                      List alle paneler")
    print("  add <widget-navn> [panel] [--index N]  Tilføj widget til panel")
    print("  remove|rm <widget-id> [panel]  Fjern widget fra panel")
    print("  available [--panel]         List tilgængelige widget-typer")
    print("                              --panel: vis kun panel-kompatible")
    print("  move <widget-id> <index>    Move widget to position in panel")
    print("  config <widget-id> [key] [value]  Read/write widget config")
    print("                              No key: show all config")
    print("                              Key only: read value")
    print("                              Key + value: write value")
    print("                              --panel N: specify panel (default 2)")
    print("                              --group G: config group (default General)")
    print("  info <widget-navn>          Vis info om en widget")
    print("  search <søgeord> [options]  Søg efter widgets på KDE Store")
    print("                              --page N: vis side N")
    print("                              --all: hent alle sider")
    print("  help                        Vis denne hjælp")
    print()
    print("Eksempler:")
    print("  kde-panel list")
    print("  kde-panel available --panel")
    print("  kde-panel search \"command output\"")
    print("  kde-panel search text --page 2")
    print("  kde-panel search text --all")
    print("  kde-panel add org.kde.plasma.digitalclock")
    print("  kde-panel add org.kde.plasma.digitalclock 2 --index 3")
    print("  kde-panel config 34")
    print("  kde-panel config 34 command")
    print("  kde-panel config 34 command 'cat ~/.backup-status'")
    print("  kde-panel move 34 3")
    print("  kde-panel remove 42")
    print("  kde-panel info org.kde.plasma.systemtray")
    print()
    print("Debug:")
    print("  kde-panel --debug list")
    print("  kde-panel --debug search kwlejka")

def main():
    global DEBUG
    
    # Tjek for --debug flag
    if '--debug' in sys.argv:
        DEBUG = True
        sys.argv.remove('--debug')
    
    if len(sys.argv) < 2:
        show_help()
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == 'list':
        list_widgets()
    
    elif command == 'panels':
        list_panels()
    
    elif command == 'add':
        if len(sys.argv) < 3:
            print("Fejl: Mangler widget-navn", file=sys.stderr)
            print("Brug: kde-panel add <widget-navn> [panel-id] [--index N]")
            sys.exit(1)
        widget_name = sys.argv[2]
        panel_id = 0
        index = None
        i = 3
        while i < len(sys.argv):
            if sys.argv[i] == '--index' and i + 1 < len(sys.argv):
                index = int(sys.argv[i + 1])
                i += 2
            else:
                panel_id = int(sys.argv[i])
                i += 1
        add_widget(widget_name, panel_id, index)
    
    elif command == 'remove' or command == 'rm':
        if len(sys.argv) < 3:
            print("Fejl: Mangler widget-id", file=sys.stderr)
            print("Brug: kde-panel remove <widget-id> [panel-id]")
            sys.exit(1)
        widget_id = int(sys.argv[2])
        panel_id = int(sys.argv[3]) if len(sys.argv) > 3 else 2  # Default til panel 2
        remove_widget(widget_id, panel_id)
    
    elif command == 'available':
        filter_panel = '--panel' in sys.argv
        list_available(filter_panel)
    
    elif command == 'move':
        if len(sys.argv) < 4:
            print("Fejl: Mangler widget-id og index", file=sys.stderr)
            print("Brug: kde-panel move <widget-id> <index> [panel-id]")
            sys.exit(1)
        widget_id = int(sys.argv[2])
        index = int(sys.argv[3])
        panel_id = int(sys.argv[4]) if len(sys.argv) > 4 else 2
        move_widget(widget_id, index, panel_id)

    elif command == 'config':
        if len(sys.argv) < 3:
            print("Fejl: Mangler widget-id", file=sys.stderr)
            print("Brug: kde-panel config <widget-id> [key] [value]")
            sys.exit(1)
        widget_id = int(sys.argv[2])
        
        # Parse optional flags
        panel_id = 2
        group = "General"
        remaining = []
        i = 3
        while i < len(sys.argv):
            if sys.argv[i] == '--panel' and i + 1 < len(sys.argv):
                panel_id = int(sys.argv[i + 1])
                i += 2
            elif sys.argv[i] == '--group' and i + 1 < len(sys.argv):
                group = sys.argv[i + 1]
                i += 2
            else:
                remaining.append(sys.argv[i])
                i += 1
        
        key = remaining[0] if len(remaining) > 0 else None
        value = remaining[1] if len(remaining) > 1 else None
        config_widget(widget_id, panel_id, key, value, group)
    
    elif command == 'info':
        if len(sys.argv) < 3:
            print("Fejl: Mangler widget-navn", file=sys.stderr)
            print("Brug: kde-panel info <widget-navn>")
            sys.exit(1)
        widget_name = sys.argv[2]
        show_widget_info(widget_name)
    
    elif command == 'search':
        if len(sys.argv) < 3:
            print("Fejl: Mangler søgeord", file=sys.stderr)
            print("Brug: kde-panel search <søgeord> [--page N] [--all]")
            sys.exit(1)
        
        # Parse arguments
        page = 1
        show_all = False
        query_parts = []
        i = 2
        while i < len(sys.argv):
            if sys.argv[i] == '--page' and i + 1 < len(sys.argv):
                page = int(sys.argv[i + 1])
                i += 2
            elif sys.argv[i] == '--all':
                show_all = True
                i += 1
            else:
                query_parts.append(sys.argv[i])
                i += 1
        
        query = ' '.join(query_parts)
        search_widgets(query, page=page, show_all=show_all)
    
    elif command == 'help' or command == '--help' or command == '-h':
        show_help()
    
    else:
        print(f"Ukendt kommando: {command}", file=sys.stderr)
        show_help()
        sys.exit(1)

if __name__ == '__main__':
    main()