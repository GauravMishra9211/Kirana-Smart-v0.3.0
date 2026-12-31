# Day 1 + 2 acceptance checklist

Run these on localhost with practice data.

- [ ] Server starts; health endpoint returns 200; /docs opens.
- [ ] English and Hindi product interface loads; the language survives navigation.
- [ ] Add supplier and category; edit both; existing product category labels follow a rename.
- [ ] Add product with an optional photograph; product appears in list.
- [ ] Different packet sizes can be registered under distinct SKUs.
- [ ] Duplicate SKU (including different capitalization) returns 409.
- [ ] Invalid threshold, empty name or unsupported unit returns 422.
- [ ] Search English name, Hindi name, SKU and pack size; category filter works.
- [ ] Edit metadata and thresholds; supplier can be cleared.
- [ ] Upload replacement image; remove image; invalid image and oversized upload are rejected.
- [ ] Archive removes product from active list; restore brings it back; no hard delete.
- [ ] Restart application and confirm saved records and photos remain.
- [ ] Run python -m pytest -v (17 checks in supplied release).
- [ ] Check phone-sized browser viewport and language readability.
- [ ] If migrating, confirm the original database backup remains and all prior products are visible.

Stock and selling price are **not** included as functioning flows until Days 3 and 4.
