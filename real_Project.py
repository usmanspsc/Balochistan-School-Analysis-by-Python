import sys
sys.stdout.reconfigure(encoding="utf-8")

import os
import geopandas as gpd
import folium

# ---------- Settings (sirf yahan change karein) ----------
UC_FILE = "Data/Balochistan_Only.geojson"   # GitHub case-sensitive hai: folder ka naam "Data" hi ho
SCHOOL_FILE = "Data/School.geojson"
UC_NAME_COL = "UC_NAME"
SCHOOL_NAME_COL = "SCHOOL_NAM"
DISTRICT_COL = None        # agar UC layer me district column hai to likhein, misal "DISTRICT"
SIMPLIFY_DEG = 0.001       # boundary halki karne ke liye (~100 m); html chhoti rakhta hai
# ----------------------------------------------------------

# 1. Files parhein
ucs = gpd.read_file(UC_FILE)
schools = gpd.read_file(SCHOOL_FILE)
print("Number of Union Councils (UCs):", len(ucs))
print("Number of Schools:", len(schools))

# Column names check karein, galat hon to saaf message de
for df, col, label in [(ucs, UC_NAME_COL, "UC file"), (schools, SCHOOL_NAME_COL, "School file")]:
    if col not in df.columns:
        raise SystemExit(f"{label}: column '{col}' nahi mila. Maujood columns: {df.columns.tolist()}")

# 2. Cleaning: khali geometry hatayen, naam fill karein
ucs = ucs[ucs.geometry.notna() & ~ucs.geometry.is_empty].copy()
schools = schools[schools.geometry.notna() & ~schools.geometry.is_empty].copy()
ucs["geometry"] = ucs.geometry.make_valid()
schools["school_name"] = schools[SCHOOL_NAME_COL].fillna("No Name")
ucs["uc_name"] = ucs[UC_NAME_COL].fillna("Unknown UC")
if DISTRICT_COL:
    ucs["district"] = ucs[DISTRICT_COL].fillna("Unknown")

# 3. CRS ek karein (WGS84)
if ucs.crs is None:
    ucs = ucs.set_crs("EPSG:4326")
if schools.crs is None:
    schools = schools.set_crs("EPSG:4326")
ucs = ucs.to_crs("EPSG:4326")
schools = schools.to_crs("EPSG:4326")

# 4. IMPORTANT: har UC ko unique ID dein. Bohat se UCs ka naam same hota hai,
#    is liye naam par group karne se alag UCs ke schools mix ho jate hain.
ucs = ucs.reset_index(drop=True)
ucs["uc_id"] = ucs.index

# 5. Spatial join: har school kis UC me hai
#    "intersects" use kiya taake boundary par wale schools bhi pakre jayen
joined = gpd.sjoin(
    schools[["school_name", "geometry"]],
    ucs[["uc_id", "geometry"]],
    how="left",
    predicate="intersects",
)
joined = joined[~joined.index.duplicated(keep="first")]   # overlap me ek school do baar na ginein

outside = int(joined["uc_id"].isna().sum())
print(f"\nSchools jo kisi UC ke andar nahi: {outside} ({outside / len(joined):.1%})")

# 6. Har UC me schools ginein (uc_id se, naam se nahi)
count = joined.groupby("uc_id").size()
ucs["school_count"] = ucs["uc_id"].map(count).fillna(0).astype(int)

label_cols = ["uc_name"] + (["district"] if DISTRICT_COL else [])
print("\n=== Top 10 Union Councils With Most Schools ===")
print(ucs.nlargest(10, "school_count")[label_cols + ["school_count"]].to_string(index=False))

# 7. Bila school UCs
zero = ucs[ucs["school_count"] == 0]
print(f"\nNumber of UCs With No Schools: {len(zero)} ({len(zero) / len(ucs):.1%})")
print(zero[label_cols].head(10).to_string(index=False))

# 8. CSV save karein
result_df = ucs[["uc_id"] + label_cols + ["school_count"]].sort_values("school_count", ascending=False)
result_df = result_df.rename(columns={"uc_name": "Union_Council", "district": "District", "school_count": "School_Count"})
result_df.to_csv("Schools_results.csv", index=False, encoding="utf-8-sig")
print("\nCSV Saved - Schools_results.csv")

# 9. Map: sirf zaroori columns, halki geometry, popup band (warna index.html bohat bari ho jati hai)
ucs_map = ucs[label_cols + ["school_count", "geometry"]].copy()
ucs_map["geometry"] = ucs_map.geometry.simplify(SIMPLIFY_DEG, preserve_topology=True)

m = ucs_map.explore(
    column="school_count",
    cmap="YlOrRd",
    legend=True,
    tooltip=label_cols + ["school_count"],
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

# 10. index.html (GitHub Pages isi ko dikhata hai)
m.save("index.html")
size_mb = os.path.getsize("index.html") / 1e6
print(f"Map Saved - index.html ({size_mb:.1f} MB)")
if size_mb > 50:
    print("WARNING: index.html bohat bari hai. SIMPLIFY_DEG barhayen (misal 0.005) ya schools ko cluster karein.")
