import json
import itertools

def calculate_scope_intent_prob(sensitivity, magnitude, operator, priority, delay, urgency):
    """
    Calculates P(scope_intent=local_impact) based on parent states.
    P(global_optimization) = 1 - P(local_impact)
    """
    # Base Score for Local Impact (0 to 1)
    # Higher score = more likely Local Impact
    # Default base for a "Novice" or uncertain system might be slightly conservative
    score = 0.8 # Default bias towards Local
    
    # --- Contextual Modifiers ---

    # 1. Schedule Sensitivity
    # Fragile schedule -> Risky to move things -> But if you HAVE to move things, might need Global.
    # However, "Fragility" logic in plan says: "Fragile state strongly increases probability of Global intent... because they HAVE to."
    if sensitivity == "fragile":
        score -= 0.3 # Pushes towards Global
    else: # robust
        score += 0.1 # Can afford Local
        
    # 2. Change Magnitude
    if magnitude == "minor":
        score += 0.2
    elif magnitude == "major":
        score -= 0.2 # Big changes need Global scope
        
    # 3. User Stated Priority
    if priority == "stability":
        score += 0.3
    elif priority == "task_completion":
        score -= 0.2
        
    # 4. Accepts Collateral Delay
    if delay == "no":
        score += 0.2
    else: # yes
        score -= 0.2
        
    # 5. Urgency Level
    if urgency == "critical":
        score -= 0.4 # Critical usually implies doing whatever it takes (Global)
        
    # --- Operator Profile Overrides ---
    # These profiles act as strong priors that shift the baseline
    
    if operator == "operator_a": # THE STABILIZER (Risk Averse)
        score += 0.4 # Strong push to Local
    
    elif operator == "operator_b": # THE MAXIMIZER (Efficiency)
        score -= 0.5 # Strong push to Global
        
    elif operator == "operator_c": # THE VIP HANDLER
        # Depends on priority. If stability is stated, likely local. If task_completion, global.
        # But real VIP logic is in task_priority parent, which isn't here. 
        # We use user_stated_priority as proxy or rely on the other factors.
        # Let's say they are generally balanced but sensitive to context.
        pass # No strong inherent bias, lets context drive it.

    elif operator == "operator_d": # THE CRISIS MANAGER
        # If urgency is critical, they switch to Global (already handled by urgency modifier).
        # If urgency is normal, they are conservative.
        if urgency == "normal":
            score += 0.3 
            
    elif operator == "operator_e": # THE NOVICE (Uncertainty)
        # Novice defaults to system default (Local), but high entropy means scores should be closer to 0.5
        # We dampen the previous adjustments to bring it closer to 0.5?
        # Or just let the base score (Local) stand but with less conviction.
        # Let's reset closer to 0.5 but slightly local.
        score = (score + 0.6) / 2 # Dampens extremes

    # Clamp score to [0.01, 0.99]
    prob_local = max(0.01, min(0.99, score))
    return prob_local

def generate_cpt():
    # Parent States
    states = {
        "schedule_sensitivity": ["robust", "fragile"],
        "change_magnitude": ["minor", "moderate", "major"],
        "operator_profile": ["operator_a", "operator_b", "operator_c", "operator_d", "operator_e"],
        "user_stated_priority": ["stability", "task_completion"],
        "accepts_collateral_delay": ["yes", "no"],
        "urgency_level": ["normal", "critical"]
    }
    
    # Order must match the 'variables' list in JSON (excluding child)
    # variables: ["scope_intent", "schedule_sensitivity", "change_magnitude", "operator_profile", "user_stated_priority", "accepts_collateral_delay", "urgency_level"]
    parent_order = [
        "schedule_sensitivity", 
        "change_magnitude", 
        "operator_profile", 
        "user_stated_priority", 
        "accepts_collateral_delay", 
        "urgency_level"
    ]
    
    # Generate all combinations
    combinations = itertools.product(*[states[p] for p in parent_order])
    
    probs_local = []
    probs_global = []
    
    for combo in combinations:
        # Map combo back to variable names
        args = dict(zip(parent_order, combo))
        
        p_local = calculate_scope_intent_prob(
            args["schedule_sensitivity"],
            args["change_magnitude"],
            args["operator_profile"],
            args["user_stated_priority"],
            args["accepts_collateral_delay"],
            args["urgency_level"]
        )
        
        probs_local.append(round(p_local, 4))
        probs_global.append(round(1 - p_local, 4))
        
    return [probs_local, probs_global]

def generate_congestion_cpt():
    # P(Congestion | Weather)
    # Weather: clear, rain, storm
    # Congestion: low, high, critical
    # Columns correspond to Weather states
    
    # Col 1: Clear
    # Low: 0.9, High: 0.1, Crit: 0.0
    c_clear = [0.9, 0.1, 0.0]
    
    # Col 2: Rain
    # Low: 0.1, High: 0.7, Crit: 0.2
    c_rain = [0.1, 0.7, 0.2]
    
    # Col 3: Storm - Plan says: Crit=0.9, High=0.1, Low=0.0
    c_storm = [0.0, 0.1, 0.9]
    
    # The JSON format seems to be [Row1_Values, Row2_Values, Row3_Values]
    # Row 1 (Low): [Clear_Low, Rain_Low, Storm_Low]
    row_low = [c_clear[0], c_rain[0], c_storm[0]]
    row_high = [c_clear[1], c_rain[1], c_storm[1]]
    row_crit = [c_clear[2], c_rain[2], c_storm[2]]
    
    return [row_low, row_high, row_crit]

def generate_urgency_cpt():
    # P(Urgency | Priority, Status)
    # Priority: emergency, vip_passenger, standard_cargo
    # Status: optimal, maintenance_due, critical_fault
    # Urgency: normal, critical
    
    # Combinations (Priority x Status): 3 x 3 = 9 columns
    # Order: Iterate Priority (outer), Status (inner)? Or vice versa?
    # JSON Variables: ["urgency_level", "task_priority", "aircraft_status"]
    # Usually right-most changes fastest -> Status changes fastest.
    
    # Table 2 Logic:
    # 1. Emg, Opt -> Crit=0.9
    # 2. Emg, Maint -> Crit=0.95
    # 3. Emg, CritFault -> Crit=0.99
    # 4. VIP, Opt -> Crit=0.3
    # 5. VIP, Maint -> Crit=0.6
    # 6. VIP, CritFault -> Crit=0.95
    # 7. Std, Opt -> Crit=0.05
    # 8. Std, Maint -> Crit=0.4
    # 9. Std, CritFault -> Crit=0.6
    
    # Let's map these to probability of CRITICAL (Row 2). Normal = 1 - Critical.
    p_crit_map = [
        0.90, 0.95, 0.99, # Emergency (Opt, Maint, Crit)
        0.30, 0.60, 0.95, # VIP
        0.05, 0.40, 0.60  # Standard
    ]
    
    row_normal = [round(1-p, 2) for p in p_crit_map]
    row_critical = p_crit_map
    
    return [row_normal, row_critical]

if __name__ == "__main__":
    values = generate_cpt()
    
    # Load existing JSON
    with open("cpt_library_ambiguous.json", "r") as f:
        data = json.load(f)
        
    # Update scope_intent values
    data["scope_intent"]["values"] = values
    
    # Update vertiport_congestion
    data["vertiport_congestion"]["values"] = generate_congestion_cpt()
    
    # Update urgency_level
    data["urgency_level"]["values"] = generate_urgency_cpt()
    
    # Save back
    with open("cpt_library_ambiguous.json", "w") as f:
        json.dump(data, f, indent=2)
        
    print("Successfully updated cpt_library_ambiguous.json with new operator logic.")
