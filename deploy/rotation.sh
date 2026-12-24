# Shared by kiosk.sh and rotate.sh (sourced, not run). Needs a log() function.

# Save the rotation in the desktop's own settings (kanshi, what Screen Configuration writes), so that from the
# next start the desktop comes up the right way round instead of being turned once it's already showing.
remember_rotation() {  # <output> <transform>
  local out="$1" want="$2" f="${XDG_CONFIG_HOME:-$HOME/.config}/kanshi/config" new
  mkdir -p "$(dirname "$f")"; [[ -f "$f" ]] || : > "$f"
  new=$(awk -v out="$out" -v want="$want" '
    function turn(line) {
      if (line ~ /transform +[^ }]+/) sub(/transform +[^ }]+/, "transform " want, line)
      else if (line ~ /}[ \t]*$/ && line ~ /output.*{/) sub(/}[ \t]*$/, "transform " want " }", line)
      else sub(/[ \t]*$/, " transform " want, line)
      return line
    }
    block { if ($1 == "transform") next; if ($1 == "}") block = 0; print; next }
    $1 == "output" && ($2 == out || $2 == "\"" out "\"") {
      found = 1
      if ($0 ~ /{[ \t]*$/) { print; print "\t\ttransform " want; block = 1; next }
      print turn($0); next
    }
    { print }
    END { exit found ? 0 : 3 }' "$f")
  if (( $? == 3 )); then   # this screen has no saved settings yet: add them, naming the other screens in use too
    new+=$'\n'"profile {"$'\n'
    local o
    for o in $(wlr-randr 2>/dev/null | awk '/^[^ ]/ {o = $1} /^ *Enabled: yes/ {print o}'); do
      if [[ "$o" == "$out" ]]; then new+=$'\t'"output $o enable transform $want"$'\n'; else new+=$'\t'"output $o enable"$'\n'; fi
    done
    new+="}"
  fi
  [[ "$new" == "$(cat "$f")" ]] && return
  [[ -s "$f" && ! -f "$f.before-pixelportal" ]] && cp "$f" "$f.before-pixelportal"
  printf '%s\n' "$new" > "$f.new" && mv -f "$f.new" "$f" && log "saved rotation $want for $out in $f"
}
