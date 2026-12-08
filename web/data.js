(() => {
    const find = id => document.getElementById(id);
    const formatter = new Intl.NumberFormat(undefined, {maximumSignificantDigits: 5});
    const profile = find("profileData");
    const status = find("dataStatus");
    const select = find("chartColumn");
    let result = null;
    let filename = "";

    const format = value => value === undefined ? "—" : formatter.format(value);

    function table(headers, rows) {
        const result = document.createElement("table");
        const head = result.createTHead().insertRow();
        for (const header of headers) {
            const cell = document.createElement("th");
            cell.scope = "col";
            cell.textContent = header;
            head.append(cell);
        }
        const body = result.createTBody();
        for (const row of rows) {
            const entry = body.insertRow();
            for (const value of row) entry.insertCell().textContent = value;
        }
        return result;
    }

    function drawChart() {
        const bars = result.columns[Number(select.value)].statistics.histogram;
        const max = Math.max(...bars.map(bar => bar.count));
        const items = bars.map(bar => {
            const item = document.createElement("li");
            const label = document.createElement("span");
            label.textContent = bar.start === bar.end ? format(bar.start) : format(bar.start) + " to " + format(bar.end);
            const chart = document.createElement("progress");
            chart.max = max;
            chart.value = bar.count;
            chart.setAttribute("aria-label", label.textContent + " · " + bar.count + " rows");
            const count = document.createElement("span");
            count.textContent = format(bar.count);
            item.append(label, chart, count);
            return item;
        });
        find("histogram").replaceChildren(...items);
    }

    function show() {
        find("reportName").textContent = result.worksheet ? filename + " · " + result.worksheet : filename;
        const summary = find("datasetSummary");
        summary.replaceChildren();
        for (const [label, value] of [
            ["Rows", result.rows], ["Columns", result.columns.length],
            ["Duplicate rows", result.duplicate_rows], ["Missing cells", result.missing_cells]
        ]) {
            const item = document.createElement("div");
            const title = document.createElement("dt");
            title.textContent = label;
            const count = document.createElement("dd");
            count.textContent = format(value);
            item.append(title, count);
            summary.append(item);
        }

        find("columnTable").replaceChildren(table(
            ["Column", "Type", "Missing", "Distinct", "Min", "Max", "Mean", "Median", "Std. dev."],
            result.columns.map(column => [column.name, column.type, column.missing, column.distinct,
                ...["min", "max", "mean", "median", "std_dev"].map(stat => format(column.statistics?.[stat]))])
        ));
        select.replaceChildren();
        result.columns.forEach((column, index) => {
            if (column.type === "numeric") select.add(new Option(column.name, index));
        });
        find("distributionPanel").hidden = !select.options.length;
        if (select.options.length) drawChart();

        find("correlationPanel").hidden = !result.correlations.length;
        if (result.correlations.length) {
            find("correlationScope").textContent = `Strongest pairs across the first ${result.correlation_columns} varying numeric columns. Each pair uses its overlapping observations.`;
            find("correlationTable").replaceChildren(table(
                ["Column A", "Column B", "Shared rows", "Pearson r"],
                result.correlations.map(pair => [pair.first, pair.second, pair.rows, format(pair.pearson)])
            ));
        }
        find("previewTable").replaceChildren(table(result.columns.map(column => column.name), result.preview));
        find("dataReport").hidden = false;
    }

    function download(name, data, type) {
        const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type}));
        const link = document.createElement("a");
        link.href = url;
        link.download = name;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    function notebook() {
        return {
            cells: [
                {cell_type: "markdown", metadata: {}, source: [
                    "# ResearchMind dataset profile\n",
                    "Set the path to your CSV or XLSX file, then run the cells locally."
                ]},
                {cell_type: "code", execution_count: null, metadata: {}, outputs: [], source: [
                    "from pathlib import Path\n",
                    "import pandas as pd\n\n",
                    "path = Path('your_dataset.csv')\n",
                    "if path.suffix.lower() == '.xlsx':\n",
                    "    frame = pd.read_excel(path, sheet_name=0)\n",
                    "else:\n",
                    "    frame = pd.read_csv(path, sep=None, engine='python')\n",
                    "frame.head(15)"
                ]},
                {cell_type: "code", execution_count: null, metadata: {}, outputs: [], source: [
                    "print(f'Rows: {len(frame):,}')\n",
                    "print(f'Duplicate rows: {frame.duplicated().sum():,}')\n",
                    "display(frame.isna().sum().rename('Missing values').to_frame())\n",
                    "if len(frame.columns):\n",
                    "    display(frame.describe(include='all'))"
                ]},
                {cell_type: "code", execution_count: null, metadata: {}, outputs: [], source: [
                    "numeric = frame.select_dtypes(include='number')\n",
                    "if not numeric.empty:\n",
                    "    display(numeric.corr())\n",
                    "    numeric.iloc[:, :12].hist(figsize=(12, 8));"
                ]}
            ],
            metadata: {kernelspec: {display_name: "Python 3", language: "python", name: "python3"}},
            nbformat: 4, nbformat_minor: 4
        };
    }

    select.addEventListener("change", drawChart);
    find("downloadProfile").addEventListener("click", () => download("researchmind-profile.json", result, "application/json"));
    find("downloadNotebook").addEventListener("click", () => download("researchmind-dataset.ipynb", notebook(), "application/x-ipynb+json"));
    find("dataForm").addEventListener("submit", async event => {
        event.preventDefault();
        const file = find("dataset").files[0];
        if (!file || file.size > 2 * 1024 * 1024) {
            status.textContent = "Choose a file up to 2 MiB.";
            return;
        }
        profile.disabled = true;
        status.textContent = "Profiling the dataset…";
        const data = new FormData();
        data.set("file", file);
        try {
            const response = await fetch("/api/data/profile", {method: "POST", body: data});
            const payload = await response.json();
            if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "Profiling failed.");
            result = payload;
            filename = file.name;
            show();
            status.textContent = "Dataset profile ready.";
        } catch (error) {
            status.textContent = error.message;
        } finally {
            profile.disabled = false;
        }
    });
})();
