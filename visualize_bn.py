import json
import networkx as nx
import matplotlib.pyplot as plt
from pathlib import Path
import sys

def visualize_bn():
    """
    Visualizes the Bayesian Network structure and prints CPTs for key nodes.
    """
    cpt_file = Path("cpt_library_ambiguous.json")
    if not cpt_file.exists():
        print(f"Error: {cpt_file} not found.")
        return

    with open(cpt_file, 'r') as f:
        cpt_data = json.load(f)

    # 1. Build the Graph
    G = nx.DiGraph()
    
    for node, data in cpt_data.items():
        G.add_node(node)
        # The 'variables' list in the JSON usually has the node itself as the first element,
        # followed by its parents.
        variables = data.get("variables", [])
        if len(variables) > 1:
            child = variables[0]
            parents = variables[1:]
            for parent in parents:
                G.add_edge(parent, child)

    # 2. Visualize
    plt.figure(figsize=(12, 10))
    pos = nx.spring_layout(G, seed=42, k=0.5) # k controls node spacing
    
    nx.draw_networkx_nodes(G, pos, node_size=2000, node_color='lightblue', alpha=0.9)
    nx.draw_networkx_edges(G, pos, width=1.5, arrowsize=20, arrowstyle='->', connectionstyle="arc3,rad=0.1")
    nx.draw_networkx_labels(G, pos, font_size=10, font_weight='bold')

    num_nodes = G.number_of_nodes()
    num_edges = G.number_of_edges()
    title = f"Bayesian Network Structure\nNodes: {num_nodes}, Edges: {num_edges}"
    plt.title(title, fontsize=14)
    plt.axis('off')
    
    output_file = "bn_structure.png"
    plt.savefig(output_file, bbox_inches='tight', dpi=300)
    print(f"Graph saved to {output_file}")
    print(f"Network Statistics: {num_nodes} nodes, {num_edges} edges.")

    # 3. Print CPT Examples
    print("\n--- Bayesian Tables (CPT) Examples ---")
    
    nodes_to_show = ["operator_profile", "weather_conditions", "vertiport_congestion"]
    
    for node in nodes_to_show:
        if node in cpt_data:
            print(f"\nNode: {node}")
            data = cpt_data[node]
            states = data["state_names"].get(node, [])
            parents = data["variables"][1:]
            
            if not parents:
                # Root node
                probs = data["values"][0] # Assuming single list for root
                # If values is list of lists for root (e.g. [[0.5], [0.5]]), flatten it
                if isinstance(probs[0], list):
                     probs = [p[0] for p in data["values"]]
                
                print(f"  Type: Root Node")
                for state, prob in zip(states, probs):
                    print(f"  P({node}={state}) = {prob}")
            else:
                # Child node
                print(f"  Type: Child Node (Parents: {', '.join(parents)})")
                # This is a simplified view, printing raw values as it's complex to map back 
                # to all parent combinations without more logic.
                print(f"  Raw CPT Values: {data['values']}")

if __name__ == "__main__":
    visualize_bn()
