# Evaluation results

Labelled reports: **74** (data/eval_set.json)

| Metric | Result |
|---|---|
| Category accuracy | 95.9% |
| Macro F1 | 0.966 |
| Priority exact match | 71.6% |
| Priority within one level | 97.3% |
| Safety recall (must be 100%) | 100.0% |
| Safety false alarms | 1 |
| Routed to the right team | 95.9% |

## Per-category F1

| Category | F1 |
|---|---|
| safety | 0.9 |
| food_safety | 1.0 |
| equipment | 0.88 |
| facilities | 1.0 |
| it_pos | 0.947 |
| supply | 1.0 |
| staffing | 1.0 |
| unknown | 1.0 |

## Misses

| ID | Report | Expected | Got | Priority exp/got |
|---|---|---|---|---|
| E003 | Ice machine stopped making ice this morning | equipment | equipment | 3/2 |
| E005 | Blender jammed and there is a burning smell coming from the motor | equipment | safety | 3/2 |
| E008 | Both espresso machines are down and we cannot make any drinks | equipment | equipment | 1/2 |
| E009 | Steam wand is a bit weak, not urgent | equipment | equipment | 4/3 |
| E010 | Milk frother stopped working, still serving with the other one | equipment | equipment | 4/3 |
| E011 | Water filter light is on for the espresso machine | equipment | equipment | 4/3 |
| E012 | Refrigerated display case is not cooling well, it reads 9 C | food_safety | food_safety | 2/1 |
| E018 | A customer told us she felt sick after eating a sandwich | food_safety | food_safety | 2/1 |
| E032 | Light bulb flickering over the seating area, no rush | facilities | facilities | 4/3 |
| E037 | Heating is not working and customers are complaining of the cold | facilities | facilities | 3/2 |
| E038 | Power is out in the whole store and we cannot trade | facilities | facilities | 1/3 |
| E043 | Receipt printer is jammed and not printing | it_pos | equipment | 3/3 |
| E045 | Cannot log in to the back office computer | it_pos | it_pos | 3/2 |
| E047 | Menu board screen is blank | it_pos | it_pos | 3/2 |
| E048 | Kiosk touch screen is not responding, minor | it_pos | it_pos | 4/3 |
| E049 | We ran out of oat milk and cups, the delivery did not arrive | supply | supply | 2/3 |
| E055 | Out of milk entirely and the supplier is late | supply | supply | 2/3 |
| E057 | Barista called in sick and I am alone on the morning shift | staffing | staffing | 2/3 |
| E060 | Shift lead is out and nobody here can close the store | staffing | staffing | 2/3 |
| E061 | We have no one to open the store tomorrow | staffing | staffing | 2/3 |
| E067 | The coffee machine is gushing water everywhere and I'm worried about the floor being slippery | equipment | safety | 2/2 |
| E069 | The card machine is fine but the receipt printer is out of paper | it_pos | it_pos | 4/2 |
| E071 | No power to the espresso machine, circuit breaker keeps tripping | equipment | equipment | 2/1 |

## Read this before quoting the numbers

The same person wrote the rules and this test set, so the scores show the rules behave as designed. They do not predict accuracy on a real company's tickets. The safety rule is deliberately tuned to over-escalate rather than miss a case. A real rollout would start with a shadow period where people triage and the copilot's answers are only compared.
