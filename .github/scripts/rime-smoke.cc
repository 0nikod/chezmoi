#include <windows.h>

#include <cstring>
#include <iostream>

#include "rime_api.h"

bool has_candidate(RimeApi* api, RimeSessionId session, const char* input,
                   const char* text, bool require_comment) {
  api->clear_composition(session);
  if (!api->simulate_key_sequence(session, input)) return false;
  RIME_STRUCT(RimeContext, context);
  if (!api->get_context(session, &context)) return false;

  bool found = false;
  for (int i = 0; i < context.menu.num_candidates; ++i) {
    const auto& candidate = context.menu.candidates[i];
    if (candidate.text && std::strcmp(candidate.text, text) == 0 &&
        (!require_comment || (candidate.comment && *candidate.comment))) {
      found = true;
      break;
    }
  }
  api->free_context(&context);
  if (!found) std::cerr << "Expected candidate missing for " << input << '\n';
  return found;
}

int main(int argc, char** argv) {
  if (argc != 4) return 2;
  const HMODULE module = LoadLibraryA(argv[1]);
  if (!module) return 3;
  const auto get_api = reinterpret_cast<RimeApi* (*)()>(
      GetProcAddress(module, "rime_get_api"));
  if (!get_api) return 4;
  auto* api = get_api();
  RIME_STRUCT(RimeTraits, traits);
  traits.shared_data_dir = argv[2];
  traits.user_data_dir = argv[3];
  traits.distribution_name = "Weasel";
  traits.distribution_code_name = "Weasel";
  traits.distribution_version = "0.17.4";
  traits.app_name = "rime.asset_smoke";
  traits.log_dir = "";
  api->setup(&traits);
  api->initialize(&traits);
  if (api->start_maintenance(True)) api->join_maintenance_thread();

  const auto session = api->create_session();
  const bool english = session && api->select_schema(session, "melt_eng");
  const bool ice = session && api->select_schema(session, "rime_ice");
  bool ok = english && ice;
  if (ice) {
    api->set_option(session, "bilingual_hint", True);
    ok &= has_candidate(api, session, "canshugaoxiaoweitiao", u8"参数高效微调", false);
    ok &= has_candidate(api, session, "nihao", u8"你好", true);
  }
  if (session) api->destroy_session(session);
  api->finalize();
  if (ok) std::cout << "melt_eng, the Qwen term and the bilingual hint passed.\n";
  return ok ? 0 : 1;
}
