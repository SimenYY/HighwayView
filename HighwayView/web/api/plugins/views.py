"""Plugin management API endpoints."""

from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile, status, Request

from HighwayView.plugins import plugin_manager

router = APIRouter()


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_plugin(file: UploadFile):
    """Upload a plugin file (.py or .zip).

    Args:
        file: The plugin file to upload.

    Returns:
        Plugin metadata and load status.
    """
    if not (file.filename.endswith(".py") or file.filename.endswith(".zip")):
        raise HTTPException(
            status_code=400,
            detail="Only .py and .zip files are supported",
        )

    file_data = await file.read()
    if len(file_data) == 0:
        raise HTTPException(status_code=400, detail="Empty file")

    success = await plugin_manager.upload_plugin(file_data, file.filename)
    if success:
        plugin_name = file.filename.replace(".py", "").replace(".zip", "")
        plugin = plugin_manager.get_plugin(plugin_name)
        if plugin:
            return {
                "status": "success",
                "message": f"Plugin {plugin_name} uploaded and loaded",
                "metadata": {
                    "name": plugin.metadata.name,
                    "version": plugin.metadata.version,
                    "protocol_type": plugin.metadata.protocol_type,
                    "driver_class": plugin.metadata.driver_class,
                    "author": plugin.metadata.author,
                    "description": plugin.metadata.description,
                },
            }
        return {"status": "success", "message": f"Plugin {plugin_name} uploaded"}
    raise HTTPException(status_code=400, detail="Failed to upload plugin")


@router.get("/")
async def list_plugins():
    """List all loaded plugins."""
    plugins = plugin_manager.list_plugins()
    return {"plugins": plugins}


@router.get("/{plugin_name}")
async def get_plugin(plugin_name: str):
    """Get details of a specific plugin."""
    plugin = plugin_manager.get_plugin(plugin_name)
    if not plugin:
        raise HTTPException(status_code=404, detail="Plugin not found")

    return {
        "name": plugin.metadata.name,
        "version": plugin.metadata.version,
        "protocol_type": plugin.metadata.protocol_type,
        "driver_class": plugin.metadata.driver_class,
        "author": plugin.metadata.author,
        "description": plugin.metadata.description,
        "loaded_at": plugin.loaded_at.isoformat(),
        "enabled": plugin.enabled,
    }


@router.post("/{plugin_name}/reload")
async def reload_plugin(plugin_name: str):
    """Reload a plugin."""
    success = await plugin_manager.reload_plugin(plugin_name)
    if success:
        return {"status": "success", "message": f"Plugin {plugin_name} reloaded"}
    raise HTTPException(
        status_code=400, detail=f"Failed to reload plugin {plugin_name}"
    )


@router.delete("/{plugin_name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plugin(plugin_name: str):
    """Delete a plugin."""
    success = await plugin_manager.delete_plugin(plugin_name)
    if not success:
        raise HTTPException(status_code=404, detail="Plugin not found")
