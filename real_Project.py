import sys
sys.stdout.reconfigure(encoding='utf-8')

import geopandas as gpd

# 1. Read the GeoJSON files from the Data folder
ucs = gpd.read_file("Data/Balochistan_Only.geojson")
schools = gpd.read_file("Data/School.geojson")

print("Number of Union Councils (UCs):", len(ucs))
print("Number of Schools:", len(schools))

# Uncomment these two lines if you need to double-check your exact attribute column names
# print("UC Columns:", ucs.columns.tolist())
# print("School Columns:", schools.columns.tolist())

# 2. Clean school names - fill missing values with "No Name"
# Replace 'SCHOOL_NAM' with your actual school name column (e.g., 'name', 'School_Name')
schools['school_name'] = schools['SCHOOL_NAM'].fillna("No Name")

# 3. Clean UC names so terminal printing and mapping work cleanly
# Replace 'UC_NAME' with your actual UC name column (e.g., 'UC', 'NAME')
ucs['uc_name'] = ucs['UC_NAME'].fillna("Unknown UC")

# 4. Unify Coordinate Reference System (CRS) to WGS84 (EPSG:4326)
ucs = ucs.to_crs("EPSG:4326")
schools = schools.to_crs("EPSG:4326")

# 5. Spatial Join - determine which Union Council each school falls within
joined = gpd.sjoin(schools, ucs, how="left", predicate="within")

print("\n=== First 10 Schools and Their Union Councils ===")
print(joined[['school_name', 'uc_name']].head(10))

# 6. Count the number of schools in each UC - sorted from highest to lowest
count = joined.groupby('uc_name').size().sort_values(ascending=False)

print("\n=== Top 10 Union Councils With Most Schools ===")
print(count.head(10))

# 7. Identify Union Councils that have zero schools
all_ucs = set(ucs['uc_name'])
has_schools = set(count.index)
no_schools = all_ucs - has_schools
print(f"\nNumber of UCs With No Schools: {len(no_schools)}")
print(list(no_schools)[:10])

# 8. Map the school counts back onto the UC polygons for choropleth coloring
ucs['school_count'] = ucs['uc_name'].map(count).fillna(0).astype(int)

# 9. Save the results to a CSV file (including UCs with 0 schools)
result_df = ucs[['uc_name', 'school_count']].sort_values(by='school_count', ascending=False)
result_df.columns = ['Union_Council', 'School_Count']
result_df.to_csv("Schools_results.csv", index=False, encoding='utf-8-sig')
print("\nCSV Saved - Schools_results.csv")

# 10. Plot the interactive choropleth map - each UC colored by its school count
m = ucs.explore(
    column='school_count',
    cmap='YlOrRd',
    legend=True,
    tooltip=['uc_name', 'school_count'],
    popup=True,
    tiles="OpenStreetMap",
    zoom_start=6,
    style_kwds=dict(weight=0.5)
)

# 11. Overlay school points on top of the map as small green markers
m = schools.explore(
    m=m,
    color='green',
    marker_kwds=dict(radius=3),
    tooltip=['school_name'],
    popup=True,
    legend=False
)

# Save as index.html so GitHub Pages renders it directly
m.save("index.html")
print("Map Saved - index.html")
