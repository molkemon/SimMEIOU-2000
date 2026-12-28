# Tables and filters

![All provinces of France](images/tables.webp)

Tabs at the top: provinces, areas, regions, countries, and also **Goods** and **Industries**, which add up the whole world or whatever you filter.

- Click a heading to sort. `Shift` click a second heading to sort by both.
- Click a row to see the place on the map.
- **View** holds the columns: add values, your own formulas, and texts such as culture or terrain. Columns that do not fit are not cut off: *5 more ›* at the right end of the headings goes on to the next ones.
- **At iteration** shows an earlier year.
- With a run in B you choose: A, B, both, or both with the change. Noise is faded: **View** says how much is real, and hides the rest or shows it. What is a percentage already changes in *points*. Sort by a change and bars show its size.
- Two runs of different length: the headings say *A at 350* and *B at 100*, and one click compares both at the last iteration they share.
- **…** at the right end: *Copy for a spreadsheet* puts the table on the clipboard, ready to paste into Excel or Google Sheets. *Save as CSV* saves it as a file.

## Filters
Type a word to search: `paris`. Or a condition:

| you want | you type |
|---|---|
| France | `superregion = "France"` |
| all land of the king of France | `owner = FRA` |
| France and England | `owner in (FRA, ENG)` |
| names that contain "burg" | `name ~ "burg"` |
| big towns | `Class_Urban > 50` |
| hungry and crowded | `TN_ProvPrc1 > 8 and Class_Total > 100` |
| not Europe | `not continent = "Europe"` |

While you type, names that fit are offered. `Tab` puts the first one in, or choose one with the arrow keys. `Enter` always filters with what **you** typed. Click into the empty box to see examples.

![The filter offers France](images/filter.webp)

If nothing fits, SimMEIOU tells you why: `region = "France"` finds nothing, because France is a superregion. One click corrects it.

Names need the spelling of the game, with quotation marks if there is a space. You can see them on the map when you change *By province* to regions, or switch on the text columns *Region* and *Superregion*.
The same filters work on the map and in scatter charts.

## Formulas
Wherever you can type a name, you can calculate:

| formula | meaning |
|---|---|
| `Class_Total * 1000 / km2` | people per square kilometre |
| `100 * Class_Urban / Class_Total` | percent of people in towns |
| `share(Class_Total)` | percent of the world |
| `share(Class_Total, region)` | percent of its region |
| `rank(TN_ProvPrc1)` | 1 = most expensive |
| `TN_ProvPrc1 / TN_ProvPrc1@100` | against iteration 100 |
| `B.TN_ProvPrc1 - A.TN_ProvPrc1` | difference of the two runs |

The press of `?` shows this list in the program.

## Why two different world populations?
Tables count everybody, about 420 million. The [health checks](Health-checks.md) and MEIOU's graphs count only provinces that belong to a country, about 388 million. The rest lives in land without an owner, mostly in America and Africa.
