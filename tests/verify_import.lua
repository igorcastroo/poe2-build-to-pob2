function verifyCatalog(text)
    local count = 0
    for id, expected in pairs(require("dkjson").decode(text)) do
        local variants = assert(data.gemsByGameId[id], id)
        local gem = assert(variants[expected.variantId], id)
        assert(gem.grantedEffect and gem.name == expected.nameSpec, id)
        count = count + 1
    end
    print("OK", count, "catalog gems")
end

-- Run with PoB2's HeadlessWrapper loaded. Test the real import, including
-- changes that happen on the first frame after loading a build.
function verifyImport(text)
    loadBuildFromXML(text, "Import test")
    runCallback("OnFrame")
    assert(not __mainObject__.promptMsg, __mainObject__.promptMsg)
    local root = assert(require("xml").ParseXML(text))[1]
    local groups, gems, slots, jewels, stages = 0, 0, 0, 0, 0
    for _, section in ipairs(root) do
        if section.elem == "Skills" then
            for _, set in ipairs(section) do
                local loaded = assert(build.skillsTab.skillSets[tonumber(set.attrib.id)])
                assert(loaded.title == set.attrib.title)
                stages = stages + 1
                for j, skill in ipairs(set) do
                    local label = loaded.title .. " / " .. skill.attrib.label
                    local group = assert(loaded.socketGroupList[j], label)
                    assert(group.label == skill.attrib.label and group.enabled, label)
                    assert(#group.gemList == #skill and #skill > 0, label)
                    groups = groups + 1
                    for k, expected in ipairs(skill) do
                        local gem = group.gemList[k]
                        local a = expected.attrib
                        local info = label .. " / " .. a.gemId
                        local data = assert(gem.gemData, info)
                        assert(not gem.errMsg and gem.enabled and data.grantedEffect, info)
                        assert(data.gameId == a.gemId and data.variantId == a.variantId, info)
                        assert(gem.level == tonumber(a.level) and gem.quality == tonumber(a.quality),
                               info .. " level " .. gem.level .. " vs " .. a.level)
                        gems = gems + 1
                    end
                end
            end
        elseif section.elem == "Items" then
            for _, node in ipairs(section) do
                if node.elem == "Item" then
                    local item = assert(build.itemsTab.items[tonumber(node.attrib.id)], node[1])
                    local base = node[1]:match("^[^\n]+\n[^\n]+\n([^\n]+)")
                    assert(item.base and item.base.name == base, node[1])
                elseif node.elem == "ItemSet" then
                    local set = assert(build.itemsTab.itemSets[tonumber(node.attrib.id)])
                    for _, slot in ipairs(node) do
                        if slot.elem == "Slot" then
                            local info = node.attrib.title .. " / " .. slot.attrib.name
                            local loaded = assert(set[slot.attrib.name], info)
                            assert(loaded.selItemId == tonumber(slot.attrib.itemId), info)
                            assert(build.itemsTab.items[loaded.selItemId], info .. " empty")
                            slots = slots + 1
                        end
                    end
                end
            end
        elseif section.elem == "Tree" then
            for i, spec in ipairs(section) do
                local live = assert(build.treeTab.specList[i])
                for _, node in ipairs(spec) do
                    if node.elem == "Sockets" then
                        for _, socket in ipairs(node) do
                            local id = tonumber(socket.attrib.nodeId)
                            assert(live.jewels[id] == tonumber(socket.attrib.itemId), "socket " .. id)
                            jewels = jewels + 1
                        end
                    end
                end
            end
        end
    end
    assert(stages > 0 and slots > 0 and gems > 0)
    print("OK", stages, "stages", groups, "skills", gems - groups, "supports", slots, "slots", jewels, "jewels")
end
