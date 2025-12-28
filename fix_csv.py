import re

def fix_csv():
    infile = "quality_experiment_results.csv"
    outfile = "quality_experiment_results_fixed.csv"
    
    with open(infile, 'r') as f:
        content = f.read()
        
    # Pattern: Look for merged lines like "1.122...GICAII_ig00"
    # Logic: "instance_id" starts with 6 chars + _ig00
    # or just insert a newline before 6chars_ig00 pattern if it's not at start of line
    
    # Simple regex to split lines that were glued
    # Look for the pattern of instance ID: [A-Z0-9]{6}_ig[0-9]{2}
    # If it appears in the middle of a line, prepend \n
    
    # Aggressive pattern matching
    # Pattern for start of a line: InstanceID, RequestID, ...
    # Ex: 2RSRVS_ig00,req_000,
    header = "instance_id,request_id,req_type,proposed_op_code,proposed_makespan,proposed_time,baseline_op_code,baseline_makespan,baseline_time"
    
    # 1. capture everything that looks like a record start
    # [A-Z0-9]{6}_ig[0-9]{2} is instance
    # req_[0-9]{3} is req id
    pattern = r'([A-Z0-9]{6}_ig[0-9]{2},req_[0-9]{3},[^,\n]+,[^,\n]+,[^,\n]+,[^,\n]+,[^,\n]+,[^,\n]+,[^,\n]+)'
    
    # Actually, simpler: just find all "Instance,Req" starts and split
    # matches = re.findall(r'([A-Z0-9]{6}_ig[0-9]{2},req_[0-9]{3},.*?)(?=[A-Z0-9]{6}_ig[0-9]{2},req_[0-9]{3},|$)', content, re.DOTALL)
    
    # Let's try splitting by the instance pattern, but we need to keep the split pattern.
    # We can just iterate findings.
    
    # Find all start indices
    record_start = re.compile(r'[A-Z0-9]{6}_ig[0-9]{2},req_[0-9]{3},')
    
    # This is better: replace any occurrence of the start pattern with "\n" + pattern
    # But only if it's not already at start of line
    # Actually, let's just obliterate all newlines giving trouble and put them back
    
    # 1. Remove all newlines to treat as one big stream (risky if meaningful, but CSV shouldn't have them in fields here)
    stream = content.replace('\n', '')
    
    # 2. Insert newline before every record start
    # We use a unique marker first to avoid confusion
    stream = record_start.sub(lambda m: '\n' + m.group(0), stream)
    
    lines = stream.split('\n')
    clean_lines = [header]
    
    for line in lines:
        line = line.strip()
        if not line: continue
        if line.startswith('instance_id'): continue # skip header in body
        
        # Check field count
        parts = line.split(',')
        if len(parts) >= 9:
            # excessive fields might be trailing garbage from previous read overlap, trim to 9
            clean_line = ','.join(parts[:9])
            clean_lines.append(clean_line)
            
    with open(outfile, 'w', newline='') as f:
        f.write('\n'.join(clean_lines))

    print(f"Fixed CSV saved to {outfile}")

if __name__ == "__main__":
    fix_csv()
