import sys
sys.stdout.reconfigure(encoding="utf-8")

import os
import pandas as pd
import geopandas as gpd
import folium

# ================= SETTINGS (sirf yahan change karein) =================
UC_FILE = "Data/Balochistan_Only.geojson"   # GitHub case-sensitive hai: folder ka naam "Data" hi ho
SCHOOL_FILE = "Data/School.geojson"

UC_NAME_COL = "UC"             # UC ka naam
TEHSIL_COL = "TEHSIL"          # tehsil (na ho to None likhein)
DISTRICT_COL = "DISTRICT"      # district (na ho to None likhein)
EXISTING_COUNT_COL = "School"  # UC file me pehle se maujood school count (na ho to None)

SCHOOL_NAME_COL = "SCHOOL_NAM" # schools file me school ka naam (galat ho to khud dhoond leta hai)
SIMPLIFY_DEG = 0.001           # boundary halki karne ke liye (~100 m), html chhoti rakhta hai
# ========================================================================


def pick_col(df, wanted, keywords, label):
    """Column ka naam wapas deta hai. Na mile to keywords se dhoondta hai, warna None."""
    if wanted and wanted in df.columns:
        return wanted
    for k in keywords:
        for c in df.columns:
            if c != "geometry" and k in c.lower():
                print(f"NOTE: {label}: '{wanted}' nahi mila, '{c}' use kar raha hun")
                return c
    print(f"WARNING: {label}: column nahi mila. Maujood columns: {[c for c in df.columns if c != 'geometry']}")
    return None


# 1. Files parhein
ucs = gpd.read_file(UC_FILE)
schools = gpd.read_file(SCHOOL_FILE)
print("Number of Union Councils (UCs):", len(ucs))
print("Number of Schools:", len(schools))
print("UC columns:", [c for c in ucs.columns if c != "geometry"])
print("School columns:", [c for c in schools.columns if c != "geometry"])

# 2. Columns check karein (galat naam par script rukti nahi, saaf message deti hai)
uc_col = pick_col(ucs, UC_NAME_COL, ["uc_name", "ucname", "uc", "union"], "UC file (UC naam)")
if uc_col is None:
    raise SystemExit("UC naam ka column nahi mila. UC_NAME_COL set karein.")
tehsil_col = pick_col(ucs, TEHSIL_COL, ["tehsil", "tahsil"], "UC file (tehsil)") if TEHSIL_COL else None
district_col = pick_col(ucs, DISTRICT_COL, ["district", "dist"], "UC file (district)") if DISTRICT_COL else None
existing_col = pick_col(ucs, EXISTING_COUNT_COL, ["school"], "UC file (pehle se school count)") if EXISTING_COUNT_COL else None
school_col = pick_col(schools, SCHOOL_NAME_COL, ["school_nam", "name"], "School file (school naam)")

# 3. Cleaning
ucs = ucs[ucs.geometry.notna() & ~ucs.geometry.is_empty].copy()
schools = schools[schools.geometry.notna() & ~schools.geometry.is_empty].copy()
ucs["geometry"] = ucs.geometry.make_valid()

schools["school_name"] = schools[school_col].fillna("No Name") if school_col else "No Name"
ucs["uc_name"] = ucs[uc_col].fillna("Unknown UC")
ucs["tehsil"] = ucs[tehsil_col].fillna("Unknown") if tehsil_col else ""
ucs["district"] = ucs[district_col].fillna("Unknown") if district_col else ""

# 4. CRS ek karein (WGS84)
if ucs.crs is None:
    ucs = ucs.set_crs("EPSG:4326")
if schools.crs is None:
    schools = schools.set_crs("EPSG:4326")
ucs = ucs.to_crs("EPSG:4326")
schools = schools.to_crs("EPSG:4326")

# 5. Har UC ko unique ID dein (bohat se UCs ka naam same hota hai, is liye naam par ginti ghalat hoti hai)
ucs = ucs.reset_index(drop=True)
ucs["uc_id"] = ucs.index

# 6. Spatial join: har school kis UC me hai ("intersects": boundary par wale schools bhi pakre jayen)
joined = gpd.sjoin(
    schools[["school_name", "geometry"]],
    ucs[["uc_id", "geometry"]],
    how="left",
    predicate="intersects",
)
joined = joined[~joined.index.duplicated(keep="first")]   # overlap me ek school do baar na ginein

outside = int(joined["uc_id"].isna().sum())
print(f"\nSchools jo kisi UC ke andar nahi: {outside} ({outside / len(joined):.1%})")

# 7. Har UC me schools ginein (uc_id se)
count = joined.groupby("uc_id").size()
ucs["school_count"] = ucs["uc_id"].map(count).fillna(0).astype(int)

label_cols = ["uc_name"] + (["tehsil"] if tehsil_col else []) + (["district"] if district_col else [])

print("\n=== Top 10 Union Councils With Most Schools ===")
print(ucs.nlargest(10, "school_count")[label_cols + ["school_count"]].to_string(index=False))

# 8. Bila school UCs
zero = ucs[ucs["school_count"] == 0]
print(f"\nNumber of UCs With No Schools: {len(zero)} ({len(zero) / len(ucs):.1%})")
print(zero[label_cols].head(10).to_string(index=False))

# 9. Check: hamari ginti vs UC file ka pehle se maujood "School" count
if existing_col:
    ucs["existing_count"] = pd.to_numeric(ucs[existing_col], errors="coerce")
    ucs["difference"] = ucs["school_count"] - ucs["existing_count"]
    valid = ucs["existing_count"].notna()
    same = int((ucs.loc[valid, "difference"] == 0).sum())
    print("\n=== Count Check (hamari ginti vs UC file ka '%s' column) ===" % existing_col)
    print(f"Total schools (hamari ginti):      {int(ucs['school_count'].sum())}")
    print(f"Total schools (UC file ka column): {int(ucs['existing_count'].sum())}")
    print(f"UCs jahan dono barabar hain: {same} / {int(valid.sum())} ({same / max(int(valid.sum()), 1):.1%})")
    print("\nSab se bara farq wale 10 UCs:")
    top_diff = ucs.loc[valid].assign(abs_diff=ucs["difference"].abs()).nlargest(10, "abs_diff")
    print(top_diff[label_cols + ["school_count", "existing_count", "difference"]].to_string(index=False))

# 10. CSV save karein
csv_cols = ["uc_id"] + label_cols + ["school_count"] + (["existing_count", "difference"] if existing_col else [])
result_df = ucs[csv_cols].sort_values("school_count", ascending=False)
result_df = result_df.rename(columns={
    "uc_name": "Union_Council", "tehsil": "Tehsil", "district": "District",
    "school_count": "School_Count", "existing_count": "Existing_School_Count", "difference": "Difference",
})
result_df.to_csv("Schools_results.csv", index=False, encoding="utf-8-sig")
print("\nCSV Saved - Schools_results.csv")

# 11. Map (sirf zaroori columns, halki geometry, popup band taake index.html chhoti rahe)
map_cols = label_cols + ["school_count"] + (["existing_count"] if existing_col else [])
ucs_map = ucs[map_cols + ["geometry"]].copy()
ucs_map["geometry"] = ucs_map.geometry.simplify(SIMPLIFY_DEG, preserve_topology=True)

m = ucs_map.explore(
    column="school_count",
    cmap="YlOrRd",
    legend=True,
    tooltip=map_cols,
    popup=False,
    tiles="OpenStreetMap",
    zoom_start=6,
    style_kwds=dict(weight=0.5),
    name="Union Councils",
)

m = schools[["school_name", "geometry"]].explore(
    m=m,
    color="green",
    marker_kwds=dict(radius=3),
    tooltip=["school_name"],
    popup=False,
    legend=False,
    name="Schools",
)
folium.LayerControl().add_to(m)    # schools ko on/off karne ka button

# 12. index.html (GitHub Pages isi ko dikhata hai)
m.save("index.html")
size_mb = os.path.getsize("index.html") / 1e6
print(f"Map Saved - index.html ({size_mb:.1f} MB)")
if size_mb > 50:
    print("WARNING: index.html bohat bari hai. SIMPLIFY_DEG barhayen (misal 0.005) ya schools ka sample lein.")
