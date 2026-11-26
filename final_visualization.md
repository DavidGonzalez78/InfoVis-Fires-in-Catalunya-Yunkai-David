## Comment about the final visualization

The final visualization is a Streamlit dashboard that stacks the four charts vertically, in the order of the questions. We did not merge them into one figure: each chart already answers its question on its own, and combining them would add clutter.

All quantity-based encodings share the same Reds palette: fires per km² in the map, the provincial shares, and the mean fires per year in the heatmap. The causes chart uses a separate categorical palette, since its categories have no order. Titles, subtitles and legends follow one format, with units stated explicitly.

Aesthetic changes include removing redundant gridlines and borders and placing legends away from the data. Each chart is centred at a fixed height, so the dashboard reads top to bottom without horizontal scrolling.