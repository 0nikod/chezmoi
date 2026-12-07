local bilingual_hint = {}
local random_seeded = false
local NBSP = "\194\160"
local NON_ASCII = "[\128-\255]"
local dictionary_configs = {
  zh_to_en = "bilingual_zh_en.json",
  en_to_zh = "bilingual_en_zh.json",
}
-- An enabled direction is true until its environment holds a converter.
-- The weak cache shares converters without extending their lifetime.
local converters = setmetatable({}, { __mode = "v" })

local function is_chinese_codepoint(codepoint)
  return (codepoint >= 0x3400 and codepoint <= 0x4DBF)
    or (codepoint >= 0x4E00 and codepoint <= 0x9FFF)
    or (codepoint >= 0xF900 and codepoint <= 0xFAFF)
    or (codepoint >= 0x20000 and codepoint <= 0x2FA1F)
    or (codepoint >= 0x30000 and codepoint <= 0x323AF)
end

-- Validate the whole string, including bytes after the first Han character.
-- librime-lua can run with Lua versions that lack the utf8 library.
local function has_chinese(text)
  local index = text:find(NON_ASCII)
  local found = false
  while index do
    local first = text:byte(index)
    local width, codepoint, minimum
    if first < 0xC2 or first > 0xF4 then
      return false
    elseif first < 0xE0 then
      width, codepoint, minimum = 2, first - 0xC0, 0x80
    elseif first < 0xF0 then
      width, codepoint, minimum = 3, first - 0xE0, 0x800
    else
      width, codepoint, minimum = 4, first - 0xF0, 0x10000
    end
    for offset = 1, width - 1 do
      local byte = text:byte(index + offset)
      if not byte or byte < 0x80 or byte > 0xBF then
        return false
      end
      codepoint = codepoint * 0x40 + (byte - 0x80)
    end
    if codepoint < minimum or codepoint > 0x10FFFF
      or (codepoint >= 0xD800 and codepoint <= 0xDFFF) then
      return false
    end
    found = found or is_chinese_codepoint(codepoint)
    index = text:find(NON_ASCII, index + width)
  end
  return found
end

-- Keep this identical to the keys accepted by scripts/build.py.
local function is_english(text)
  return string.match(text, "^[A-Za-z][A-Za-z'%-]*$") ~= nil
end

local function select_translation(forms, mode)
  if not forms or #forms == 0 then
    return nil
  end
  if mode == "first" then
    return forms[1]
  elseif mode == "all" then
    return table.concat(forms, " / ")
  end
  return forms[math.random(#forms)]
end

local function load_converter(env, direction)
  local config_name = dictionary_configs[direction]
  local converter = converters[config_name]
  if not converter then
    local ok, result = false, "Opencc is unavailable"
    if Opencc then
      ok, result = pcall(Opencc, config_name)
    end
    if not ok or not result then
      env[direction] = false
      if log and log.error then
        local reason = ok and "Opencc returned nil" or tostring(result)
        log.error("bilingual_hint disabled " .. direction
          .. " (" .. config_name .. "): " .. reason)
      end
      return nil
    end
    converter = result
    converters[config_name] = converter
  end
  env[direction] = converter
  return converter
end

local function enabled(env)
  return (env.zh_to_en or env.en_to_zh)
    and env.engine.context:get_option("bilingual_hint")
end

function bilingual_hint.init(env)
  local config = env.engine.schema.config
  env.zh_to_en = config:get_bool("bilingual_hint/zh_to_en") ~= false
  env.en_to_zh = config:get_bool("bilingual_hint/en_to_zh") ~= false
  env.translation_mode = config:get_string("bilingual_hint/translation_mode")
  if env.translation_mode ~= "first"
    and env.translation_mode ~= "all"
    and env.translation_mode ~= "random" then
    env.translation_mode = "random"
  end
  env.separator = config:get_string("bilingual_hint/separator") or " · "

  -- A Lua tags_match replaces Rime's default matching for the filter namespace.
  local list = config:get_list(env.name_space .. "/tags")
  local tags = {}
  if list then
    for index = 0, list.size - 1 do
      local value = list:get_value_at(index)
      if value then
        tags[#tags + 1] = value.value
      end
    end
  end
  env.tags = tags

  if env.translation_mode == "random" and not random_seeded then
    math.randomseed(os.time())
    random_seeded = true
  end
end

function bilingual_hint.tags_match(segment, env)
  if not segment or not enabled(env) then
    return false
  end
  for _, tag in ipairs(env.tags) do
    if segment:has_tag(tag) then
      return true
    end
  end
  return #env.tags == 0
end

function bilingual_hint.func(input, env)
  -- Older librime-lua versions can call the filter without tags_match.
  if not enabled(env) then
    for candidate in input:iter() do
      yield(candidate)
    end
    return
  end

  for candidate in input:iter() do
    local text = candidate.text
    local direction, key
    if env.en_to_zh and is_english(text) then
      direction, key = "en_to_zh", text:lower()
    elseif env.zh_to_en and has_chinese(text) then
      direction, key = "zh_to_en", text
    end

    local hint
    if direction then
      local converter = env[direction]
      if converter == true then
        converter = load_converter(env, direction)
      end
      if converter then
        hint = select_translation(converter:convert_word(key), env.translation_mode)
      end
    end

    if hint then
      hint = string.gsub(hint, NBSP, " ")
      local comment = candidate.comment
      if comment and comment ~= "" then
        hint = comment .. env.separator .. hint
      end
      -- ShadowCandidate inherits the original candidate's range and quality.
      yield(ShadowCandidate(candidate, candidate.type, text, hint, false))
    else
      yield(candidate)
    end
  end
end

function bilingual_hint.fini(env)
  env.zh_to_en = nil
  env.en_to_zh = nil
end

return bilingual_hint
