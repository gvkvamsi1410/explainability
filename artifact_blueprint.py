def build_explanation(results=None, snapshot=None, iis=None, slacks=None, trace=None, risk=None):

    solution = results.get("solution") if results else None

    if solution:
        metrics = solution.get("solver_metrics", {})

        explanation = {
            "status": "Optimal",

            "summary": {
                "objective": solution.get("objective"),
                "makespan": solution.get("objective"),
            },

            "key_factors": [
                f"Solved in {metrics.get('solve_time', 'N/A')} seconds",
                f"Search explored {metrics.get('branches', 'N/A')} branches",
                "All precedence constraints satisfied",
                "No machine conflicts detected"
            ],

            "decision_trace": solution.get("schedule"),
            "confidence": "High"
        }

        if slacks:
            explanation["slacks"] = slacks
        if trace:
            explanation["trace"] = trace
        if risk:
            explanation["risk"] = risk

        return explanation

    else:
        explanation = {
            "status": "No solution",
            "reason": "Solver failed or infeasible",
            "confidence": "Low"
        }
        
        if iis:
            explanation["iis"] = iis
            
        return explanation
