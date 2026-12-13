"""Optional local stdio MCP server. No arbitrary paths, shell or network actions."""
from mcp.server.fastmcp import FastMCP
from lexid.tracking import associate
from lexid.rigmap import candidate_map

server=FastMCP("LEXID MOV2RIG Review")

@server.tool()
def review_detections(frames:list, people:int)->dict:
    """Associate local detection data (up to 1800 frames); report uncertainty."""
    if len(frames)>1800:
        raise ValueError("maximum 1800 frames per request")
    return associate(frames,people)

@server.tool()
def review_bones(preset:str,bones:list[str])->dict:
    """Suggest candidate bone mappings; human rig review remains required."""
    if len(bones)>2000:
        raise ValueError("maximum 2000 bone names")
    return candidate_map(preset,bones)

if __name__=="__main__":
    server.run(transport="stdio")
