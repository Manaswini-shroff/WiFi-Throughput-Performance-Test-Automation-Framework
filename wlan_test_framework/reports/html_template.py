"""HTML report template for WiFi test results."""

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, sans-serif;
            margin: 40px;
            background: #f5f6fa;
            color: #2d3436;
        }}
        h1 {{
            color: #2c3e50;
            border-bottom: 3px solid #3498db;
            padding-bottom: 10px;
        }}
        .summary {{
            display: flex;
            gap: 20px;
            margin: 20px 0;
        }}
        .summary-card {{
            background: white;
            border-radius: 8px;
            padding: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            text-align: center;
            min-width: 120px;
        }}
        .summary-card .number {{
            font-size: 2em;
            font-weight: bold;
        }}
        .summary-card .label {{
            color: #636e72;
            font-size: 0.9em;
        }}
        .passed .number {{ color: #27ae60; }}
        .failed .number {{ color: #e74c3c; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            background: white;
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        th {{
            background: #2c3e50;
            color: white;
            padding: 12px 16px;
            text-align: left;
        }}
        td {{
            padding: 10px 16px;
            border-bottom: 1px solid #ecf0f1;
        }}
        tr.pass td {{ background: #f0fff0; }}
        tr.fail td {{ background: #fff0f0; }}
        td.status {{
            font-weight: bold;
            text-align: center;
        }}
        tr.pass td.status {{ color: #27ae60; }}
        tr.fail td.status {{ color: #e74c3c; }}
        .footer {{
            margin-top: 20px;
            color: #636e72;
            font-size: 0.85em;
        }}
    </style>
</head>
<body>
    <h1>{title}</h1>
    <p>Generated: {timestamp}</p>

    <div class="summary">
        <div class="summary-card">
            <div class="number">{total}</div>
            <div class="label">Total Tests</div>
        </div>
        <div class="summary-card passed">
            <div class="number">{passed}</div>
            <div class="label">Passed</div>
        </div>
        <div class="summary-card failed">
            <div class="number">{failed}</div>
            <div class="label">Failed</div>
        </div>
        <div class="summary-card">
            <div class="number">{duration}</div>
            <div class="label">Duration</div>
        </div>
    </div>

    <table>
        <thead>
            <tr>
                <th>Test Name</th>
                <th>Measured Value</th>
                <th>Threshold</th>
                <th>Result</th>
                <th>Duration</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>

    <div class="footer">
        <p>WLAN Performance Test Automation Framework v1.0.0</p>
    </div>
</body>
</html>"""
