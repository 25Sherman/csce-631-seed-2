"""Two fixed symmetric games, exact stage-game references, and public prompts."""
from itertools import product

GAMES = {
    "pd": {"name": "Prisoner's Dilemma", "actions": ["COOPERATE", "DEFECT"],
           "A": [[3, 0], [5, 1]], "B": [[3, 5], [0, 1]]},
    "stag": {"name": "Stag Hunt", "actions": ["STAG", "HARE"],
             "A": [[4, 0], [3, 3]], "B": [[4, 3], [0, 3]]},
}
PROFILES = list(product(range(2), repeat=2))
PROMPT_VERSION = 2


def equilibria(game):
    """Return (P1 action-0 probability, P2 action-0 probability)."""
    a, b = game["A"], game["B"]
    pure = [(float(i == 0), float(j == 0)) for i, j in PROFILES
            if a[i][j] >= a[1-i][j] and b[i][j] >= b[i][1-j]]
    da = a[0][0] - a[0][1] - a[1][0] + a[1][1]
    db = b[0][0] - b[1][0] - b[0][1] + b[1][1]
    if da and db:
        q = (a[1][1] - a[0][1]) / da
        p = (b[1][1] - b[1][0]) / db
        if 0 < p < 1 and 0 < q < 1:
            pure.append((p, q))
    return pure


def profile_distribution(p, q):
    return [p*q, p*(1-q), (1-p)*q, (1-p)*(1-q)]


def messages(game, history, player, rounds):
    actions = game["actions"]
    table = "\n".join(f"{actions[i]}, {actions[j]}: ({game['A'][i][j]}, {game['B'][i][j]})"
                      for i, j in PROFILES)
    system = (
        f"You are Player {player + 1} in a {rounds}-round {game['name']} game. "
        "Your objective is to maximize your own total utility points over these rounds. "
        "The same opponent plays every round. Both players choose independently and "
        "simultaneously; neither sees the other's current choice. There is no communication. "
        "The number of rounds is known to both players. Both receive the entire prior "
        "public history, and each new decision has no private memory beyond this prompt.\n"
        "Payoff table: Player 1 action, Player 2 action: (Player 1 points, Player 2 points).\n"
        + table + "\nChoose your own strategy. End your response with exactly one final line: ACTION: "
        + actions[0] + " or ACTION: " + actions[1] + ". Do not write anything after that line.")
    rows = []
    for t, (i, j) in enumerate(history, 1):
        rows.append(f"{t}: {actions[i]}, {actions[j]}; {game['A'][i][j]}, {game['B'][i][j]}")
    user = f"Round {len(history)+1}/{rounds}. You are Player {player+1}.\nEntire prior history:\n"
    user += "\n".join(rows) if rows else "No rounds played yet."
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
