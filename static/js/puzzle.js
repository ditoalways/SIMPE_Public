(function () {
    const SIZE = 3;
    const TOTAL = SIZE * SIZE;

    const boardEl = document.getElementById("puzzle-board");
    const statusEl = document.getElementById("puzzle-status");
    const shuffleBtn = document.getElementById("puzzle-shuffle");
    if (!boardEl || !statusEl) {
        return;
    }

    const imageUrl = boardEl.dataset.imageUrl || "";
    let tiles = [];
    let emptyIndex = TOTAL - 1;

    function solvedOrder() {
        return Array.from({ length: TOTAL }, (_, i) => i);
    }

    function isSolved() {
        return tiles.every((value, index) => value === index);
    }

    function neighborsOf(index) {
        const row = Math.floor(index / SIZE);
        const col = index % SIZE;
        const neighbors = [];
        if (row > 0) {
            neighbors.push(index - SIZE);
        }
        if (row < SIZE - 1) {
            neighbors.push(index + SIZE);
        }
        if (col > 0) {
            neighbors.push(index - 1);
        }
        if (col < SIZE - 1) {
            neighbors.push(index + 1);
        }
        return neighbors;
    }

    function swap(a, b) {
        const tmp = tiles[a];
        tiles[a] = tiles[b];
        tiles[b] = tmp;
        emptyIndex = tiles.indexOf(TOTAL - 1);
    }

    function shuffle(moves = 120) {
        tiles = solvedOrder();
        emptyIndex = TOTAL - 1;
        let lastMoved = -1;
        for (let i = 0; i < moves; i += 1) {
            const options = neighborsOf(emptyIndex).filter((n) => n !== lastMoved);
            const pick = options[Math.floor(Math.random() * options.length)];
            const prevEmpty = emptyIndex;
            swap(emptyIndex, pick);
            lastMoved = prevEmpty;
        }
        if (isSolved()) {
            shuffle(moves + 10);
        }
    }

    function setStatus() {
        if (isSolved()) {
            statusEl.textContent = "¡Excelente! Completaste el rompecabezas.";
            statusEl.classList.add("is-success");
        } else {
            statusEl.textContent = "Sigue ordenando las piezas…";
            statusEl.classList.remove("is-success");
        }
    }

    function tileBackgroundPosition(tileValue) {
        const row = Math.floor(tileValue / SIZE);
        const col = tileValue % SIZE;
        const x = (col / (SIZE - 1)) * 100;
        const y = (row / (SIZE - 1)) * 100;
        return `${x}% ${y}%`;
    }

    function render() {
        boardEl.innerHTML = "";
        boardEl.style.setProperty("--puzzle-cols", SIZE);
        boardEl.style.setProperty("--puzzle-rows", SIZE);

        tiles.forEach((tileValue, slotIndex) => {
            if (tileValue === TOTAL - 1) {
                const empty = document.createElement("div");
                empty.className = "puzzle-tile puzzle-tile-empty";
                empty.setAttribute("aria-hidden", "true");
                boardEl.appendChild(empty);
                return;
            }

            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "puzzle-tile";
            btn.style.backgroundImage = `url("${imageUrl}")`;
            btn.style.backgroundPosition = tileBackgroundPosition(tileValue);
            btn.setAttribute("aria-label", `Pieza ${tileValue + 1}`);
            btn.addEventListener("click", () => {
                if (!neighborsOf(emptyIndex).includes(slotIndex)) {
                    return;
                }
                swap(slotIndex, emptyIndex);
                render();
                setStatus();
            });
            boardEl.appendChild(btn);
        });
    }

    function init() {
        shuffle();
        render();
        setStatus();
    }

    if (shuffleBtn) {
        shuffleBtn.addEventListener("click", () => {
            statusEl.textContent = "Mezclando piezas…";
            statusEl.classList.remove("is-success");
            shuffle();
            render();
            setStatus();
        });
    }

    init();
})();
