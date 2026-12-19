"""Read-only reuse of a packed static shader group in a new material."""
from protocol import Failure

OP = 'node.bind_packed_shader_group'

# These node classes name external files independently of Image IDs.
_EXTERNAL_NODE_TYPES = {'ShaderNodeScript', 'ShaderNodeTexIES'}
_MAX_GROUPS = 128
_MAX_NODES = 4096
_MAX_DEPTH = 32


def _local(item):
    return not (item.library or item.override_library or item.is_embedded_data)


def closure(group):
    """Validate the bounded local shader tree and all of its reachable images."""
    import bpy

    active, groups, images = set(), {}, {}
    node_count = 0

    def reject_socket_ids(sockets):
        for socket in sockets:
            if isinstance(getattr(socket, 'default_value', None), bpy.types.ID):
                raise Failure('UNSUPPORTED', 'Packed shader groups cannot carry ID socket defaults')

    def visit(tree, depth):
        nonlocal node_count
        if tree.bl_idname != 'ShaderNodeTree' or not _local(tree) or tree.animation_data:
            raise Failure('UNSUPPORTED', 'Binding requires local, non-animated ShaderNodeTree data')
        pointer = tree.as_pointer()
        if pointer in active:
            raise Failure('CONFLICT', 'Packed shader group contains a recursive group dependency')
        if pointer in groups:
            return
        node_count += len(tree.nodes)
        if depth >= _MAX_DEPTH or len(groups) >= _MAX_GROUPS or len(tree.nodes) > 500 or node_count > _MAX_NODES:
            raise Failure('UNSUPPORTED', 'Packed shader group closure exceeds the static node budget')
        active.add(pointer)
        groups[pointer] = tree.name
        reject_socket_ids(tree.interface.items_tree)
        for node in tree.nodes:
            if node.bl_idname in _EXTERNAL_NODE_TYPES:
                raise Failure('UNSUPPORTED', 'Packed shader groups cannot contain script or IES nodes')
            reject_socket_ids(node.inputs)
            reject_socket_ids(node.outputs)
            for prop in node.bl_rna.properties:
                if prop.type != 'POINTER':
                    continue
                value = getattr(node, prop.identifier)
                if not isinstance(value, bpy.types.ID):
                    continue
                if prop.identifier == 'node_tree' and node.bl_idname == 'ShaderNodeGroup':
                    visit(value, depth + 1)
                elif prop.identifier == 'image' and isinstance(value, bpy.types.Image):
                    if (not _local(value) or value.source not in ('FILE', 'GENERATED')
                            or not value.packed_file or len(value.packed_files) != 1
                            or value.packed_file.size <= 0):
                        raise Failure('UNSUPPORTED', 'Shader group image must be a packed local still: ' + value.name)
                    images[value.as_pointer()] = value.name
                else:
                    raise Failure('UNSUPPORTED', 'Unqualified shader group ID reference: ' + prop.identifier)
        active.remove(pointer)

    visit(group, 0)
    return {'groups': sorted(groups.values()), 'packed_images': sorted(images.values())}


def source(name):
    import bpy, scenes
    return scenes.find(bpy.data.node_groups, name)


def bind(op):
    import nodes, scenes

    tree = nodes.tree_for(op['tree'])
    node = scenes.find(tree.nodes, op['node'])
    if node.bl_idname != 'ShaderNodeGroup' or node.node_tree is not None:
        raise Failure('CONFLICT', 'Binding requires a newly added, unbound ShaderNodeGroup')
    group = source(op['group'])
    verified = closure(group)
    node.node_tree = group
    if node.node_tree != group:
        raise Failure('VALIDATION_FAILED', 'Blender did not retain the named shader group')
    scenes.update()
    return {'material': op['tree']['name'], 'node': node.name, 'group': group.name, **verified}


def require_bound(records):
    import bpy, scenes

    for row in records:
        material = scenes.find(bpy.data.materials, row['material'])
        node = scenes.find(material.node_tree.nodes, row['node'])
        group = source(row['group'])
        if node.bl_idname != 'ShaderNodeGroup' or node.node_tree != group:
            raise Failure('VALIDATION_FAILED', 'Saved packed shader group binding does not match the request')
        verified = closure(group)
        if verified != {key: row[key] for key in ('groups', 'packed_images')}:
            raise Failure('VALIDATION_FAILED', 'Saved packed shader group dependency list changed')
