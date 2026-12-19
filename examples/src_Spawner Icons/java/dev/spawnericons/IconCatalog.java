package dev.spawnericons;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

public final class IconCatalog {
   private static final String LIST_PATH = "/assets/spawnericons/icons.txt";
   private static final int MAX_ENTRIES = 1024;
   private static final int MAX_NAME_LENGTH = 64;
   private static volatile Set<String> vanillaPaths = Set.of();

   private IconCatalog() {
   }

   static void load() {
      Set<String> names = new HashSet<>();

      try {
         label66: {
            try (InputStream in = IconCatalog.class.getResourceAsStream("/assets/spawnericons/icons.txt")) {
               if (in != null) {
                  BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));

                  while (true) {
                     String line;
                     if ((line = reader.readLine()) == null || names.size() >= 1024) {
                        break label66;
                     }

                     String name = line.trim();
                     if (isValidPath(name)) {
                        names.add(name);
                     }
                  }
               }

               SpawnerIcons.LOG.error("Icon list {} missing from jar; no mob icons will be drawn", "/assets/spawnericons/icons.txt");
            }

            return;
         }
      } catch (IOException e) {
         SpawnerIcons.LOG.error("Failed to read icon list {}", "/assets/spawnericons/icons.txt", e);
         return;
      }

      vanillaPaths = Collections.unmodifiableSet(names);
      SpawnerIcons.LOG.info("Loaded {} spawner mob icons", names.size());
   }

   public static String iconFor(String namespace, String path) {
      return "minecraft".equals(namespace) && vanillaPaths.contains(path) ? "textures/gui/mob/" + path + ".png" : null;
   }

   private static boolean isValidPath(String name) {
      if (!name.isEmpty() && name.length() <= 64) {
         for (int i = 0; i < name.length(); i++) {
            char c = name.charAt(i);
            if ((c < 'a' || c > 'z') && (c < '0' || c > '9') && c != '_') {
               return false;
            }
         }

         return true;
      } else {
         return false;
      }
   }
}
